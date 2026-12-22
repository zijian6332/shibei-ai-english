"""VocabApp, MIT. Original scheduler, reviews, queues, entries, glosses and assessment.
The catalogue loader accepts an explicit external data directory instead of a Qt path.
"""
import os
from pathlib import Path

DATA = Path(os.getenv('SHIBEI_VOCAB_DATA', r'D:\personal_project\doing\vocab-app\vocab-app\data'))
PERSONAL = 'personal-linguaclip'
