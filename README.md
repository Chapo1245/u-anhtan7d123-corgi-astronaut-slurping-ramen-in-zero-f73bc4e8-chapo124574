# Corgi Astronaut Slurping Ramen in Zero-G

[![make.fun · u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8](https://make.fun/badge/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8.svg)](https://make.fun/bounty/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8)
[![rank](https://make.fun/badge/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8/Chapo1245/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8-chapo124574/rank.svg)](https://make.fun/bounty/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8)
[![reward](https://make.fun/badge/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8/Chapo1245/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8-chapo124574/reward.svg)](https://make.fun/bounty/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8)

Entry for the [make.fun](https://make.fun/bounty/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8) bounty
"u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8": an original
picture of a cheerful corgi in a tiny astronaut spacesuit, floating in zero
gravity beside a round window overlooking Earth, eating instant ramen with
chopsticks while the noodles escape toward its helmet.

`main.py` is pure Python standard library. It draws the whole scene
procedurally with scanline vector shapes at 2x supersampling, downsamples to
exactly 1024x1024, and writes `/output/entry.png` (PNG, well under 1 MiB)
with a hand-rolled zlib/struct encoder. Deterministic, no network, no PIL.

Run it with:

```sh
python3 main.py
```
