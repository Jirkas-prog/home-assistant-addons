"""Verify an assigned encoder with a generated clip through the scoped file transport."""
import os
import subprocess
import tempfile

from route import remote_args


def verify(client, peer):
    with tempfile.TemporaryFile() as frames, tempfile.TemporaryFile() as encoded:
        frames.write(b"YUV4MPEG2 W320 H180 F12:1 Ip A1:1 C420jpeg\n")
        for i in range(12):
            frames.write(b"FRAME\n" + bytes([32+i*12]) * (320*180) + bytes([128]) * (320*180//2))
        frames.flush()

        def run(args, source, dest):
            source.seek(0)
            fds = (source.fileno(), dest.fileno())
            env = {"PATH":"/usr/bin:/bin", "HOME":"/nonexistent",
                   "FFMPEG_OVER_IP_CLIENT_AUTH_SECRET":peer["secret"],
                   "FFMPEG_OVER_IP_CLIENT_ADDRESS":peer["address"],
                   "VIDEO_TUNNEL_INPUT_FD":str(fds[0]),"VIDEO_TUNNEL_OUTPUT_FD":str(fds[1])}
            return subprocess.run([client,*args],env=env,pass_fds=fds,capture_output=True,timeout=35)

        args = remote_args(["-nostdin","-hide_banner","-loglevel","error","-y","-f","yuv4mpegpipe",
                            "-i","/input.mp4","-vf","scale=1280:720","-c:v","h264","-maxrate","2500k","-bufsize","5000k",
                            "-movflags","+faststart","/encoded-video/check.mp4"], peer.get("codec","nvenc"))
        args[-1] = "/output.mp4"
        result = run(args,frames,encoded)
        if result.returncode or os.fstat(encoded.fileno()).st_size < 128:
            return "sampleEncodeFailed"
        # Re-open the returned MP4 as the source, decode it and count the output frames.
        with tempfile.TemporaryFile() as sink:
            result = run(["-nostdin","-v","error","-xerror","-progress","pipe:1","-i","/input.mp4",
                          "-map","0:v:0","-f","null","-"],encoded,sink)
        if result.returncode or b"frame=12" not in result.stdout.splitlines() or b"progress=end" not in result.stdout:
            return "sampleDecodeFailed"
        return "sampleOK"
