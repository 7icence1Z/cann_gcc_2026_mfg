#!/bin/bash
cat /workspace/dsh/c2/oracle_c2.py
echo '== driver3 argv handling =='; grep -nE 'argv|ref|verify|K|<' /workspace/dsh/c2/driver3.cpp | head -40
