to: a2b899650bf2896c3

---- message ----
Note from the main session: your wait loops `until ! pgrep -f "mutate.py M"` matched their own bash command line (it contains the pattern), so they could never finish. The mutations had already finished — 16 results are in /tmp/review_l/mut_results.jsonl and no mutate.py process is running. I killed the stuck waiting shells (pids 1316, 2204, 2345, 2452, 3364), so your last command returned early; please read the results file directly. Use `pgrep -f "[m]utate.py M"` if you need to wait again. My earlier request still stands: a short interim list of findings, marking those that would change coverage numbers.
