"""Path of hard_n500_d3_s1 as JSON; generated from the repository's seeded generator if missing."""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, 'n500.json')
if not os.path.exists(PATH):
    sys.path.insert(0, os.path.join(HERE, '..', '..', '..', 'src'))
    from timeline_repair.generators import generate_hard_timeline
    json.dump(generate_hard_timeline(500, 3.0, 1), open(PATH, 'w'))
