"""Inspect saved threadtime logcat locally. Do not export raw messages."""
import argparse
from collections import Counter
from pathlib import Path
import re

LINE = re.compile(r'\s+(\d+)\s+\d+\s+[VDIWEFA]\s+(\S+?)\s*:\s?(.*)')
TARGET = re.compile(r'Process: com\.oplus\.camera(?::[\w.]+)?, PID: (\d+)\b')
FRAME = re.compile(r'\bat ([\w.$]+)\(([\w.$:-]+)\)')
EXCEPTION = re.compile(r'(?:Caused by: )?([\w.$]+(?:Exception|Error))\b')


def summarize(lines):
    counts = Counter()
    pending = {}
    for line in lines:
        match = LINE.search(line)
        if not match:
            continue
        pid, tag, msg = match.groups()
        if tag == 'ActivityManager' and re.search(r'Start proc \d+:com\.oplus\.camera(?:[:/])', msg):
            counts['process starts'] += 1
        if tag != 'AndroidRuntime':
            continue
        if msg.startswith('FATAL EXCEPTION:'):
            pending[pid] = False
        target = TARGET.match(msg)
        if target and target[1] == pid and pending.get(pid) is False:
            counts['OEM Camera Java fatal blocks'] += 1
            pending[pid] = True
        if pending.get(pid) is not True:
            continue
        cause = EXCEPTION.match(msg.strip())
        if cause:
            counts['exception chain: ' + cause[1]] += 1
            if 'CameraAdapterUtils' in msg:
                counts['exception mentions CameraAdapterUtils'] += 1
        frame = FRAME.search(msg)
        if frame and (frame[1].startswith(('gb.x0.', 'gb.x0$', 'com.oplus.camera.'))
                      or frame[2].startswith('FeatureManager.java')):
            counts['frame: ' + frame[1] + '(' + frame[2] + ')'] += 1
    return counts


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('logcat', type=Path)
    with parser.parse_args().logcat.open(errors='replace') as stream:
        result = summarize(stream)
    print('Captured OEM Camera Java fatal blocks', result['OEM Camera Java fatal blocks'])
    for key, value in result.most_common():
        if key != 'OEM Camera Java fatal blocks':
            print(value, key)
