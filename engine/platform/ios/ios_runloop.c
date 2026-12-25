/*
ios_runloop.c - waits on the iOS main thread, in its run loop

A main thread that sleeps between frames (nanosleep, as Host_Autosleep's
frame limiter did) is never idle in its run loop, and UIKit then holds
touches back for seconds, up to a minute, and lets them through in a
burst. So the wait for the next frame runs the main run loop until its
time is up (touches, display links and the main queue's blocks are
handled while the game waits), with only the last fraction of a
millisecond in a busy wait. As the Raze port's IOS_WaitRunLoop.

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.
*/

#include "common.h"
#include "platform/platform.h"
#include <time.h>
#include <CoreFoundation/CoreFoundation.h>

// wait this many seconds in the main run loop; false (nothing done) off
// the main thread, where the caller sleeps as before
qboolean IOS_WaitRunLoop( double seconds )
{
	if( CFRunLoopGetCurrent( ) != CFRunLoopGetMain( ))
		return false;

	const double until = Platform_DoubleTime( ) + seconds;
	for( ;; )
	{
		const double now = Platform_DoubleTime( );
		if( now + 0.0002 >= until )
			break;
		if( CFRunLoopRunInMode( kCFRunLoopDefaultMode, until - now - 0.0001, true ) == kCFRunLoopRunFinished )
		{
			// (nothing in the run loop to wait on: sleep, as before)
			const double left = until - Platform_DoubleTime( ) - 0.0002;
			if( left > 0.0 )
			{
				struct timespec ts = { (time_t)left, (long)(( left - (time_t)left ) * 1e9 ) };
				nanosleep( &ts, NULL );
			}
			break;
		}
	}

	// the last moments in a busy wait, as Host_Autosleep's own code, so
	// the frame starts on time
	while( Platform_DoubleTime( ) < until )
		;
	return true;
}
