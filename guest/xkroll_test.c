#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>

#define INJ "/proc/self/xk-inject-fork-fail"
static int fail = 0;
static void chk(int ok, const char *what) { printf("CHK %s %s\n", what, ok ? "PASS" : "FAIL"); if (!ok) fail = 1; }
static int wait_file(const char *p) { for (int i=0;i<300;i++){ if(access(p,F_OK)==0) return 0; usleep(100000);} return -1; }
static unsigned long read_ulong(const char *path, const char *key) {
    char buf[256]; FILE *f = fopen(path, "r"); if (!f) return 0; unsigned long v = 0;
    while (fgets(buf, sizeof(buf), f)) { char *p = strstr(buf, key); if (p) { v = strtoul(p + strlen(key), NULL, 10); break; } }
    fclose(f); return v;
}
static unsigned long read_pfn(unsigned long va) { char p[128]; snprintf(p,sizeof(p),"/proc/self/xk-pfn-%lx",va); return read_ulong(p,"pfn="); }
static unsigned long read_count_va(unsigned long va) { char p[128]; snprintf(p,sizeof(p),"/proc/self/xk-pfn-%lx",va); return read_ulong(p,"count="); }
static unsigned long read_count_pfn(unsigned long pfn) { char p[128]; snprintf(p,sizeof(p),"/proc/self/xk-count-%lx",pfn); return read_ulong(p,"count="); }
static int write_all(const char *v) { int fd=open(INJ,O_WRONLY); if(fd<0) return -1; int n=write(fd,v,strlen(v)); close(fd); return n; }
static unsigned long read_inject(void) { return read_ulong(INJ,""); }

static void inject_preflight(void) {
    printf("INJ_PREFLIGHT_BEGIN\n");
    unsigned long initial = read_inject();
    int n1 = write_all("1");
    unsigned long after_one = read_inject();
    int n0 = write_all("0");
    unsigned long after_zero = read_inject();
    printf("INJ_READ initial=%lu after_one=%lu after_zero=%lu writes=%d/%d\n", initial, after_one, after_zero, n1, n0);
    chk(initial != 0 && initial != 1, "initial_disabled");
    chk(n1 == 1 && after_one == 1, "write_read_one");
    chk(n0 == 1 && after_zero != 0 && after_zero != 1, "clear_contract");
    printf("INJ_PREFLIGHT_END\n");
}

int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr, "usage: %s inject|rollback|reuse|sparse2 gobase\n", argv[0]); return 2; }
    const char *mode = argv[1]; const char *go = argv[2];
    size_t len = 8 * 4096;
    if (strcmp(mode,"inject")==0) { inject_preflight(); return fail; }
    if (strcmp(mode,"rollback")==0) {
        char go1[256], go2[256]; snprintf(go1,sizeof(go1),"%s-start",go); snprintf(go2,sizeof(go2),"%s-end",go);
        char *p = mmap(NULL,4*4096,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
        if (p==MAP_FAILED){perror("mmap");return 1;}
        for(int i=0;i<4;i++) p[i*4096]=(char)i;
        printf("ROLL pid=%d base=%lu\n",getpid(),(unsigned long)p); fflush(stdout);
        if (wait_file(go1)!=0){fprintf(stderr,"handshake timeout\n");return 3;}
        inject_preflight();
        if (fail) { printf("ROLL_ABORT preflight\n"); fflush(stdout); return 1; }
        write_all("1");
        errno = 0;
        pid_t pid = fork();
        if (pid < 0) {
            printf("ROLL_FORK_ERR errno=%d\n", errno); chk(errno == 12, "enomem"); chk(1,"rollback_branch_consumed");
        } else if (pid == 0) { _exit(0); }
        else { int st=0; waitpid(pid,&st,0); printf("ROLL_FORK_OK status=%d\n", st); chk(0,"fork_must_fail"); }
        write_all("0");
        chk(read_inject() != 0 && read_inject() != 1, "inject_cleared");
        fflush(stdout);
        printf("ROLL_DONE fail=%d\n", fail); fflush(stdout);
        if (wait_file(go2)!=0){fprintf(stderr,"handshake2 timeout\n");return 3;}
        pid_t pid2 = fork();
        if (pid2 < 0) { printf("ROLL_FORK2_ERR errno=%d\n", errno); chk(0,"control_fork"); }
        else if (pid2 == 0) { _exit(0); }
        else { int st=0; waitpid(pid2,&st,0); printf("ROLL_FORK2_DONE status=%d\n", st); chk(WIFEXITED(st)&&WEXITSTATUS(st)==0,"control_ok"); }
        fflush(stdout); sleep(1); return fail;
    }
    if (strcmp(mode,"reuse")==0) {
        char *p = mmap(NULL,len,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
        if (p==MAP_FAILED){perror("mmap");return 1;}
        for(int i=0;i<8;i++) p[i*4096]=(char)i;
        unsigned long old[8]; for(int i=0;i<8;i++) old[i]=read_pfn((unsigned long)(p+i*4096));
        printf("REUSE_OLD pid=%d base=%lu pfns=%lu,%lu,%lu,%lu,%lu,%lu,%lu,%lu\n",getpid(),(unsigned long)p,
               old[0],old[1],old[2],old[3],old[4],old[5],old[6],old[7]);
        munmap(p,len);
        for(int i=0;i<8;i++) { unsigned long c=read_count_pfn(old[i]); printf("REUSE_ZERO pfn=%lu count=%lu\n",old[i],c); chk(c==0,"freed_zero"); }
        int hit=0; int iter=0;
        for(iter=1; iter<=60 && !hit; iter++) {
            char *q=mmap(NULL,len,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
            if(q==MAP_FAILED){perror("mmap2");return 1;}
            for(int i=0;i<8;i++) q[i*4096]=(char)i;
            for(int i=0;i<8 && !hit;i++) {
                unsigned long n=read_pfn((unsigned long)(q+i*4096));
                for(int j=0;j<8;j++) if(n==old[j]) {
                    unsigned long c=read_count_va((unsigned long)(q+i*4096));
                    printf("REUSE_HIT iter=%d index=%d pfn=%lu count=%lu\n",iter,i,n,c);
                    chk(c==1,"reused_count_one"); hit=1; break;
                }
            }
            munmap(q,len);
        }
        printf("REUSE_RESULT hit=%d iterations=%d\n",hit,iter-1);
        chk(hit==1,"reuse_observed");
        return fail;
    }
    /* sparse2 */
    char *p=mmap(NULL,len,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    if(p==MAP_FAILED){perror("mmap");return 1;}
    for(int i=0;i<4;i++) p[i*4096]=(char)i;
    printf("SP2 pid=%d base=%lu\n",getpid(),(unsigned long)p); fflush(stdout);
    unsigned long pfn[4]; for(int i=0;i<4;i++) pfn[i]=read_pfn((unsigned long)(p+i*4096));
    if(wait_file(go)!=0){fprintf(stderr,"handshake timeout\n");return 3;}
    int rc1=munmap(p+2*4096,4*4096); printf("SP2_MUNMAP1 rc=%d\n",rc1);
    for(int i=0;i<4;i++) printf("SP2_POST1 off=%d pfn=%lu count=%lu\n",i,read_pfn((unsigned long)(p+i*4096)),read_count_va((unsigned long)(p+i*4096)));
    int rc2=munmap(p+2*4096,4*4096); printf("SP2_MUNMAP2 rc=%d\n",rc2);
    for(int i=0;i<4;i++) printf("SP2_POST2 off=%d pfn=%lu count=%lu\n",i,read_pfn((unsigned long)(p+i*4096)),read_count_va((unsigned long)(p+i*4096)));
    chk(read_count_va((unsigned long)(p+0*4096))==1,"kept0_one");
    chk(read_count_va((unsigned long)(p+1*4096))==1,"kept1_one");
    chk(read_pfn((unsigned long)(p+2*4096))==0,"hole2_absent");
    chk(read_pfn((unsigned long)(p+3*4096))==0,"hole3_absent");
    printf("SP2_DONE fail=%d\n",fail); fflush(stdout);
    sleep(1); return fail;
}
