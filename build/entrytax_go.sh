#!/bin/bash
nohup bash "$@" > /workspace/entrytax/nohup.log 2>&1 &
echo launched
