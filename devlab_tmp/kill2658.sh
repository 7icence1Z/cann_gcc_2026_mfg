#!/bin/bash
pkill -9 -f "bin/driver4" 
sleep 1
echo cleaned
ps -ef | grep -c "bin/driver4"
