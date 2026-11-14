// Bounded AF_UNIX request/reply and epoll readiness diagnostic.
#define _GNU_SOURCE
#include <sys/epoll.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <poll.h>
#include <unistd.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <signal.h>
static int exact_write(int fd,char c){return write(fd,&c,1)==1?0:-1;}
static int exact_read(int fd,char *c){return read(fd,c,1)==1?0:-1;}
static int run(int edge,int loops){
 int s[2];if(socketpair(AF_UNIX,SOCK_STREAM,0,s)) {perror("socketpair");return 1;}
 int syncp[2];if(pipe(syncp)){perror("pipe");return 1;}
 pid_t pid=fork();if(pid<0){perror("fork");return 1;}
 if(pid==0){close(s[0]);close(syncp[0]);int e=epoll_create1(0);if(e<0)_exit(10);struct epoll_event ev={.events=EPOLLIN|(edge?EPOLLET:0),.data.u64=0xabc};
  if(epoll_ctl(e,EPOLL_CTL_ADD,s[1],&ev))_exit(11);
  if(exact_write(syncp[1],'R'))_exit(12);close(syncp[1]);
  for(int i=0;i<loops;i++){struct epoll_event o={0};int n=epoll_wait(e,&o,1,3000);if(n!=1 || !(o.events&EPOLLIN)){fprintf(stderr,"FAIL child edge=%d iteration=%d epoll=%d errno=%d events=%x\n",edge,i,n,errno,o.events);_exit(13);}char c;if(exact_read(s[1],&c)||c!='Q'||exact_write(s[1],'A'))_exit(14);}close(e);close(s[1]);_exit(0);
 }
 close(s[1]);close(syncp[1]);char c;struct pollfd p={.fd=syncp[0],.events=POLLIN};int n=poll(&p,1,5000);if(n!=1 || exact_read(syncp[0],&c)||c!='R'){fprintf(stderr,"FAIL child registration edge=%d poll=%d errno=%d\n",edge,n,errno);kill(pid,SIGKILL);waitpid(pid,0,0);return 1;}close(syncp[0]);
 for(int i=0;i<loops;i++){if(exact_write(s[0],'Q')){fprintf(stderr,"FAIL write edge=%d i=%d errno=%d\n",edge,i,errno);kill(pid,SIGKILL);waitpid(pid,0,0);return 1;}
  struct pollfd x={.fd=s[0],.events=POLLIN};n=poll(&x,1,5000);if(n!=1||exact_read(s[0],&c)||c!='A'){fprintf(stderr,"FAIL response edge=%d i=%d poll=%d revents=%x errno=%d\n",edge,i,n,x.revents,errno);kill(pid,SIGKILL);waitpid(pid,0,0);return 1;}if((i+1)%25==0){printf("PROGRESS edge=%d %d/%d\n",edge,i+1,loops);fflush(stdout);}}
 close(s[0]);int status=0;if(waitpid(pid,&status,0)<0 || !WIFEXITED(status) || WEXITSTATUS(status)!=0){fprintf(stderr,"FAIL child status edge=%d status=%d\n",edge,status);return 1;}printf("PASS edge=%d loops=%d\n",edge,loops);fflush(stdout);return 0;
}
int main(void){setvbuf(stdout,0,_IONBF,0);signal(SIGPIPE,SIG_IGN);if(run(0,100)||run(1,100))return 1;puts("SOCKET_EPOLL_CHECK_PASS");return 0;}
