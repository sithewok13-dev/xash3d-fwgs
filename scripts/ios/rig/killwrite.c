// Rig only: LD_PRELOAD shim that kills the process (as iOS would, with no
// chance to clean up) once RIG_KILL_BYTES bytes have been written to a
// file whose path contains RIG_KILL_MATCH (default "save/"), to check
// that a save cut off mid-write leaves the old one whole.
//   gcc -shared -fPIC -O2 -o killwrite.so killwrite.c -ldl
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <signal.h>
#include <sys/types.h>

static char watched[4096];
static long written;

static void check( int fd, const char *path )
{
	const char *m = getenv( "RIG_KILL_MATCH" );
	if( getenv( "RIG_KILL_DEBUG" ) && path )
		fprintf( stderr, "killwrite: open %s -> %d\n", path, fd );
	if( fd >= 0 && fd < (int)sizeof( watched ))
		watched[fd] = path && strstr( path, m ? m : "save/" ) && strstr( path, ".sav" ) ? 1 : 0;
}

#define OPEN_WRAP( name ) \
int name( const char *path, int flags, ... ) \
{ \
	static int (*real)( const char *, int, ... ); \
	mode_t mode = 0; \
	if( !real ) real = dlsym( RTLD_NEXT, #name ); \
	if( flags & O_CREAT ) { va_list ap; va_start( ap, flags ); mode = va_arg( ap, int ); va_end( ap ); } \
	int fd = real( path, flags, mode ); \
	check( fd, ( flags & ( O_WRONLY | O_RDWR )) ? path : NULL ); \
	return fd; \
}
OPEN_WRAP( open )
OPEN_WRAP( open64 )

int openat( int dirfd, const char *path, int flags, ... )
{
	static int (*real)( int, const char *, int, ... );
	mode_t mode = 0;
	if( !real ) real = dlsym( RTLD_NEXT, "openat" );
	if( flags & O_CREAT ) { va_list ap; va_start( ap, flags ); mode = va_arg( ap, int ); va_end( ap ); }
	int fd = real( dirfd, path, flags, mode );
	check( fd, ( flags & ( O_WRONLY | O_RDWR )) ? path : NULL );
	return fd;
}

ssize_t write( int fd, const void *buf, size_t n )
{
	static ssize_t (*real)( int, const void *, size_t );
	if( !real ) real = dlsym( RTLD_NEXT, "write" );
	if( fd >= 0 && fd < (int)sizeof( watched ) && watched[fd] && getenv( "RIG_KILL_BYTES" ))
	{
		long lim = atol( getenv( "RIG_KILL_BYTES" ));
		if( getenv( "RIG_KILL_DEBUG" ))
			fprintf( stderr, "killwrite: write %d %zu (%ld so far)\n", fd, n, written );
		if( written + (long)n > lim )
		{
			real( fd, buf, lim - written > 0 ? lim - written : 0 );
			kill( getpid(), SIGKILL );
		}
		written += n;
	}
	return real( fd, buf, n );
}
