"""
Download the official UNSW-NB15 train/test partitions into data/raw/.

Run once from the project root:   python download_data.py

Official source (UNSW Canberra): https://research.unsw.edu.au/projects/unsw-nb15-dataset
Kaggle mirror:                   https://www.kaggle.com/datasets/mrwellsdavid/unsw-nb15
If the GitHub mirror below ever disappears, download the two CSVs manually from
either link above and put them in data/raw/.
"""
import hashlib
import urllib.request
from pathlib import Path

MIRROR = ("https://raw.githubusercontent.com/Nir-J/ML-Projects/master/"
          "UNSW-Network_Packet_Classification/")
FILES = {  # file name -> MD5 of the version this project was built on
    "UNSW_NB15_training-set.csv": "e55caabaa6cd4a8f1c06a227bcfababc",
    "UNSW_NB15_testing-set.csv": "e0beea40262e46168cdb81476dbc27b4",
}

raw = Path(__file__).parent / "data" / "raw"
raw.mkdir(parents=True, exist_ok=True)

for name, md5 in FILES.items():
    path = raw / name
    if not path.exists():
        print(f"Downloading {name} ...")
        urllib.request.urlretrieve(MIRROR + name, path)
    ok = hashlib.md5(path.read_bytes()).hexdigest() == md5
    print(f"{name}: {'OK' if ok else 'WARNING - checksum differs from the team version'}")
