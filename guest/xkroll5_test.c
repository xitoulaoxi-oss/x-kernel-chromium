#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>

#define INJ "/proc/self/xk-inject-fork-fail"
#define EV "/proc/self/xk-rollback-events"
static int fail = 0;
static void chk(int ok, const char *what) { printf("CHK %s %s\n", what, ok ? "PASS" : "FAIL"); if (!ok) fail = 1; }
static int wait_file(const char *p) { for (int i=0;i<300;i++){ if(access(p,F_OK)==0) return 0; usleep(100000);} return -1; }
static unsigned long read_ulong(const char *path, const char *key) {
    char buf[256]; FILE *f = fopen(path, "r"); if (!f) return 0; unsigned long v = 0;
    while (fgets(buf, sizeof(buf), f)) { char *p = strstr(buf, key); if (p) { v = strtoul(p + strlen(key), NULL, 10); break; } }
    fclose(f); return v;
}
static unsigned long read_pfn(unsigned long va){char p[128];snprintf(p,sizeof(p),"/proc/self/xk-pfn-%lx",va);return read_ulong(p,"pfn=");}
static unsigned long read_count_va(unsigned long va){char p[128];snprintf(p,sizeof(p),"/proc/self/xk-pfn-%lx",va);return read_ulong(p,"count=");}
static unsigned long read_count_pfn(unsigned long pfn){char p[128];snprintf(p,sizeof(p),"/proc/self/xk-count-%lx",pfn);return read_ulong(p,"count=");}
static int write_all(const char *v){int fd=open(INJ,O_WRONLY);if(fd<0)return -1;int n=write(fd,v,strlen(v));close(fd);return n;}
static void dump_events(void){char buf[4096];int fd=open(EV,O_RDONLY);if(fd<0){printf("EVENTS_MISSING\n");return;}int n=read(fd,buf,sizeof(buf)-1);close(fd);if(n>0){buf[n]=0;printf("EVENTS_BEGIN\n%sEVENTS_END\n",buf);}else printf("EVENTS_EMPTY\n");}

int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr,"usage: %s rollback2|reuse|sparse2 go\n",argv[0]); return 2; }
    const char *mode=argv[1]; const char *go=argv[2]; size_t len=8*4096;
    if (strcmp(mode,"rollback2")==0) {
        char go_iso[256]; snprintf(go_iso,sizeof(go_iso),"%s-iso",go);
        void *want=(void*)0x60000000UL;
        char *p=mmap(want,4*4096,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS|MAP_FIXED,-1,0);
        if(p==MAP_FAILED){perror("mmap");return 1;}
        for(int i=0;i<4;i++)p[i*4096]=(char)i;
        printf("RB2 pid=%d base=%lu\n",getpid(),(unsigned long)p);fflush(stdout);
        if(write_all("60000000 60004000 1")<0){printf("RB2_ARM_FAIL\n");return 1;}
        printf("RB2_ARMED\n");fflush(stdout);
        if(wait_file(go_iso)!=0){printf("RB2_ISO_TIMEOUT\n");return 3;}
        errno=0;
        pid_t pid=fork();
        if(pid<0){printf("RB2_FORK_ERR errno=%d\n",errno);chk(errno==12,"enomem");}
        else if(pid==0){_exit(0);}
        else{int st=0;waitpid(pid,&st,0);printf("RB2_FORK_OK status=%d\n",st);chk(0,"fork_must_fail");}
        write_all("0 0 0");
        printf("RB2_POST_WAIT\n");
        fflush(stdout);
        char gp[256]; snprintf(gp,sizeof(gp),"%s-post",go);
        if (wait_file(gp)!=0) { printf("RB2_POST_TIMEOUT\n"); return 3; }
        dump_events();
        fflush(stdout);
        pid_t pid2=fork();
        if(pid2<0){printf("RB2_CONTROL_ERR errno=%d\n",errno);chk(0,"control_fork");}
        else if(pid2==0){_exit(0);}
        else{int st=0;waitpid(pid2,&st,0);printf("RB2_CONTROL status=%d\n",st);chk(WIFEXITED(st)&&WEXITSTATUS(st)==0,"control_ok");}
        fflush(stdout); sleep(1); return fail;
    }
    if (strcmp(mode,"reuse")==0) {
        char *p=mmap(NULL,len,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
        if(p==MAP_FAILED){perror("mmap");return 1;}
        for(int i=0;i<8;i++)p[i*4096]=(char)i;
        unsigned long old[8];for(int i=0;i<8;i++)old[i]=read_pfn((unsigned long)(p+i*4096));
        printf("REUSE_OLD pfns=%lu,%lu,%lu,%lu,%lu,%lu,%lu,%lu\n",old[0],old[1],old[2],old[3],old[4],old[5],old[6],old[7]);
        munmap(p,len);
        for(int i=0;i<8;i++)chk(read_count_pfn(old[i])==0,"freed_zero");
        int hit=0,iter=0;
        for(iter=1;iter<=60&&!hit;iter++){
            char *q=mmap(NULL,len,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
            if(q==MAP_FAILED){perror("mmap2");return 1;}
            for(int i=0;i<8;i++)q[i*4096]=(char)i;
            for(int i=0;i<8&&!hit;i++){unsigned long n=read_pfn((unsigned long)(q+i*4096));
                for(int j=0;j<8;j++)if(n==old[j]){unsigned long c=read_count_va((unsigned long)(q+i*4096));
                    printf("REUSE_HIT iter=%d pfn=%lu count=%lu\n",iter,n,c);chk(c==1,"reused_count_one");hit=1;break;}}
            munmap(q,len);
        }
        printf("REUSE_RESULT hit=%d iterations=%d\n",hit,iter-1);
        return fail;
    }
    char *p=mmap(NULL,len,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    if(p==MAP_FAILED){perror("mmap");return 1;}
    for(int i=0;i<4;i++)p[i*4096]=(char)i;
    printf("SP2 pid=%d base=%lu\n",getpid(),(unsigned long)p);fflush(stdout);
    unsigned long pfn0=read_pfn((unsigned long)(p+2*4096)), pfn1=read_pfn((unsigned long)(p+3*4096));
    if(wait_file(go)!=0){printf("SP2_TIMEOUT\n");return 3;}
    int rc1=munmap(p+2*4096,4*4096);printf("SP2_MUNMAP1 rc=%d\n",rc1);
    printf("SP2_HOLE pfn2_before=%lu now=%lu count=%lu pfn3_before=%lu now=%lu count=%lu\n",pfn0,read_pfn((unsigned long)(p+2*4096)),read_count_va((unsigned long)(p+2*4096)),pfn1,read_pfn((unsigned long)(p+3*4096)),read_count_va((unsigned long)(p+3*4096)));
    printf("SP2_KEPT off0=%lu off1=%lu\n",read_count_va((unsigned long)p),read_count_va((unsigned long)(p+4096)));
    int rc2=munmap(p+2*4096,4*4096);printf("SP2_MUNMAP2 rc=%d\n",rc2);
    printf("SP2_KEPT2 off0=%lu off1=%lu\n",read_count_va((unsigned long)p),read_count_va((unsigned long)(p+4096)));
    chk(read_count_va((unsigned long)p)==1,"kept0_one");chk(read_count_va((unsigned long)(p+4096))==1,"kept1_one");
    chk(read_pfn((unsigned long)(p+2*4096))==0,"hole2_absent");
    printf("SP2_DONE fail=%d\n",fail);fflush(stdout);sleep(1);return fail;
}