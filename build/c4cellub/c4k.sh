#!/bin/bash
set +e
pkill -f driver3
pkill -f c4ab.sh
sleep 1
pgrep -c driver3 > /tmp/n.txt 2>&1
echo -n 'driver3_left='; cat /tmp/n.txt
echo KILLED
