#!/bin/bash
# _v414_launch.sh — start the build detached (the port proxy kills long calls).
B=/workspace/dsh/builds/v414-faith
rm -f "$B/build.done" "$B/build.tail" "$B/build.log" "$B/inst.log"
cd "$B" || exit 2
setsid nohup bash /workspace/dsh/scripts/_v414_build.sh > "$B/launch.log" 2>&1 < /dev/null &
echo "launched pid=$!"
sleep 2
ls -l "$B" | head -20
