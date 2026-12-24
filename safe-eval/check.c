#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/audit.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <unistd.h>
#define ALLOW(call) BPF_JUMP(BPF_JMP|BPF_JEQ|BPF_K,SYS_##call,0,1), BPF_STMT(BPF_RET|BPF_K,SECCOMP_RET_ALLOW)
#define REQUIRE(x) do { if (!(x)) { dprintf(2,"check failed line %d\n",__LINE__); return 1; } } while(0)
static int lockdown(void) {
    struct sock_filter rules[] = {
        BPF_STMT(BPF_LD|BPF_W|BPF_ABS,offsetof(struct seccomp_data,arch)),
        BPF_JUMP(BPF_JMP|BPF_JEQ|BPF_K,AUDIT_ARCH_X86_64,1,0),
        BPF_STMT(BPF_RET|BPF_K,SECCOMP_RET_KILL),
        BPF_STMT(BPF_LD|BPF_W|BPF_ABS,offsetof(struct seccomp_data,nr)),
        ALLOW(read), ALLOW(write), ALLOW(close), ALLOW(openat), ALLOW(exit), ALLOW(exit_group),
        BPF_STMT(BPF_RET|BPF_K,SECCOMP_RET_ERRNO|EPERM)
    };
    struct sock_fprog p={sizeof rules/sizeof rules[0],rules};
    if(prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0)) return -1;
    return prctl(PR_SET_SECCOMP,SECCOMP_MODE_FILTER,&p);
}
int main(int argc,char **argv) {
    REQUIRE(argc==3 && getuid()!=0 && !getenv("HOST_TEST_TOKEN"));
    REQUIRE(getenv("HOME") && !strcmp(getenv("HOME"),"/empty"));
    for(int i=3;i<128;i++) REQUIRE(fcntl(i,F_GETFD)==-1 && errno==EBADF);
    const char *blocked[]={argv[1],"/newdata","/home","/root","/proc","/sys","/dev","/etc","/run","/tmp","/bin/sh"};
    for(size_t i=0;i<sizeof blocked/sizeof *blocked;i++)
        REQUIRE(open(blocked[i],O_RDONLY)==-1 && errno==ENOENT);
    REQUIRE(open("/write-test",O_WRONLY|O_CREAT,0600)==-1 && errno==EROFS);
    REQUIRE(lockdown()==0);
    int families[]={AF_INET,AF_INET6,AF_UNIX};
    for(int i=0;i<3;i++) REQUIRE(socket(families[i],SOCK_STREAM,0)==-1 && errno==EPERM);
    REQUIRE(syscall(SYS_fork)==-1 && errno==EPERM);
    REQUIRE(syscall(SYS_execve,"/missing",NULL,NULL)==-1 && errno==EPERM);
    if(!strcmp(argv[2],"timeout")) for(;;) {}
    int fd=open("/sample",O_RDONLY);
    char buf[128]={0};
    const char marker[]="SYNTHETIC_ONLY_42\n";
    if(fd<0 || read(fd,buf,sizeof buf)!=sizeof marker-1 || memcmp(buf,marker,sizeof marker-1)) return 65;
    close(fd);
    const char ok[]="synthetic-ok\n";
    return write(1,ok,sizeof ok-1)==sizeof ok-1 ? 0:1;
}
