"""Print the condensed replies of a range of turns.  usage: show_replies.py <first> <last>"""
import re, sys
a, b = int(sys.argv[1]), int(sys.argv[2])
s = open('history/replies.md', encoding='utf-8').read()
for p in re.split(r'(?m)^## ', s)[1:]:
    m = re.match(r'turn (\d+)', p)
    if m and a <= int(m.group(1)) <= b:
        print('## ' + p.rstrip() + '\n')
