// Diagnostic only: duplicate a target fd without reading or writing it.
#define _GNU_SOURCE
#include <sys/syscall.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <poll.h>
#include <unistd.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stddef.h>
static void name(int fd, int peer) {
    struct sockaddr_storage ss={0}; socklen_t n=sizeof(ss);
    int r=peer?getpeername(fd,(struct sockaddr*)&ss,&n):getsockname(fd,(struct sockaddr*)&ss,&n);
    printf("%s rc=%d errno=%d len=%u",peer?"peer":"local",r,r<0?errno:0,(unsigned)n);
    if(r==0){ printf(" family=%d",ss.ss_family); if(ss.ss_family==AF_UNIX){struct sockaddr_un *u=(struct sockaddr_un*)&ss;size_t off=offsetof(struct sockaddr_un,sun_path);size_t k=n>off?n-off:0;if(k>sizeof(u->sun_path))k=sizeof(u->sun_path);printf(" path_hex=");for(size_t i=0;i<k;i++)printf("%02x",(unsigned char)u->sun_path[i]);}}
    puts("");
}
static void inspect(int p,int target,int quiet) {
 int f=(int)syscall(438,p,target,0);if(f<0){if(!quiet)printf("pidfd_getfd target=%d rc=%d errno=%d\n",target,f,errno);return;}
 struct sockaddr_storage ss={0};socklen_t n=sizeof(ss);int r=getpeername(f,(struct sockaddr*)&ss,&n);
 char path[64], link[256];snprintf(path,sizeof(path),"/proc/self/fd/%d",f);
 ssize_t zlink=readlink(path,link,sizeof(link)-1);if(zlink>=0)link[zlink]=0;else link[0]=0;
 if(!quiet || r==0 || strstr(link,"eventpoll")){
   printf("fd_link=%s\n",link);
   struct ucred cred={0};socklen_t clen=sizeof(cred);int cr=getsockopt(f,SOL_SOCKET,SO_PEERCRED,&cred,&clen);
   printf("peercred rc=%d errno=%d pid=%d uid=%d gid=%d\n",cr,cr<0?errno:0,cred.pid,cred.uid,cred.gid);
   printf("pidfd_getfd target=%d rc=%d errno=0\n",target,f);
   int typ=0;socklen_t m=sizeof(typ);int z=getsockopt(f,SOL_SOCKET,SO_TYPE,&typ,&m);printf("socktype rc=%d errno=%d type=%d\n",z,z<0?errno:0,typ);
   name(f,0);name(f,1);struct pollfd x={.fd=f,.events=POLLIN};z=poll(&x,1,0);printf("poll0 rc=%d errno=%d revents=%hd\n",z,z<0?errno:0,x.revents);
 }
 close(f);
}
int main(int argc,char**argv){
 if(argc!=3 && argc!=4)return 2;
 int pid=atoi(argv[1]), first=atoi(argv[2]), last=argc==4?atoi(argv[3]):first;
 if(first<0 || last<first || last>512)return 2;
 int p=(int)syscall(434,pid,0);printf("pidfd_open pid=%d rc=%d errno=%d\n",pid,p,p<0?errno:0);if(p<0)return 1;
 for(int i=first;i<=last;i++)inspect(p,i,argc==4);
 close(p);return 0;
}
