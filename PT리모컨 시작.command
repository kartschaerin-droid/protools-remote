#!/bin/bash
# 더블클릭하면 Pro Tools 리모컨 서버가 켜져요. 이 창을 닫으면 꺼져요.
cd "$(dirname "$0")"
python3 server.py
