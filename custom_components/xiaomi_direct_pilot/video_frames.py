"""Read small uncompressed frames from the shared local camera stream."""

import asyncio
from contextlib import suppress


async def async_video_frames(ffmpeg, url, *, filters, pixel_format, frame_size):
    process = await asyncio.create_subprocess_exec(
        ffmpeg, "-nostdin", "-v", "error", "-rw_timeout", "12000000", "-i", url,
        "-map", "0:v:0", "-an", "-vf", filters,
        "-pix_fmt", pixel_format, "-f", "rawvideo", "pipe:1",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
    )
    assert process.stdout is not None
    timeout = 25
    try:
        while True:
            async with asyncio.timeout(timeout):
                frame = await process.stdout.readexactly(frame_size)
            timeout = 12
            yield frame
    except asyncio.IncompleteReadError:
        return
    finally:
        if process.returncode is None:
            with suppress(ProcessLookupError):
                process.terminate()
            try:
                await asyncio.wait_for(process.wait(), 2)
            except TimeoutError:
                with suppress(ProcessLookupError):
                    process.kill()
                await process.wait()
