#!/bin/bash
echo "$(date): run_bot.sh starting, PID=$$" >> /Users/francescawright/Documents/AIBriefing/bot_wrapper.log
trap 'echo "$(date): SIGTERM received" >> /Users/francescawright/Documents/AIBriefing/bot_wrapper.log' SIGTERM
trap 'echo "$(date): SIGINT received" >> /Users/francescawright/Documents/AIBriefing/bot_wrapper.log' SIGINT
cd /Users/francescawright/Documents/AIBriefing
/Users/francescawright/Documents/AIBriefing/venv/bin/python telegram_bot.py
EXIT_CODE=$?
echo "$(date): python exited with code $EXIT_CODE" >> /Users/francescawright/Documents/AIBriefing/bot_wrapper.log
