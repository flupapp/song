# Chat song studio

Turns a chatter's own messages into a Suno song, and takes finished songs apart to learn how they work.
Python and static HTML pages; no server.

| Path | What |
| --- | --- |
| `voice.py` | one chatter's vocabulary, temper, emotes and real lines by syllable count |
| `compose.py` | `menu`, `sheet`, `check`, `payload`, `flow`, `record` |
| `dashboard.py` | builds `dashboard.html`: making a song through the Suno MCP server |
| `guide.py`, `guide/` | song anatomy: waveform, sections, stems, rhyme, theory, settings, commands |
| `analyze.py`, `analysis/` | measurable music-theory aspects per song, AI-noise check, song library |
| `topics.py`, `topics/` | what each chatter keeps talking about, over time |
| `studies/`, `catalog/`, `studies.py` | research notes (production, a case study, the voice) and searchable catalogs of genres, instruments, voice types and song shapes; `python studies.py` builds their pages |
| `training/` | a plan and drills for ear, rhyme and beat |
| `data/` | genres, song shapes, banned AI phrases, sung spellings |

## Setup

- Python 3.13 and `ffmpeg` on PATH.
- For `analyze.py` only: `python -m venv .venv`, then install `requirements.txt` into it.
- Suno MCP server: `https://api.suno.com/mcp`.

## What you supply

Nothing personal is in this repository. The tools expect:

- chat logs as JSON lines in `../personas/data/messages.jsonl`, one object per message with `user`, `ts`, `text`, `emotes`, `id`;
- `data/suno.json`, an optional account and tool snapshot for the dashboard;
- `guide/<slug>/` with `clip.json`, `align.json`, `analysis.json`, `full.mp3`, `stems/*.mp3` and `notes.json` for a song you take apart;
- `library/public.json` and `library/<clip id>/` for songs analysed without audio;
- `topics/<chatter>.json` for model-written song topics;
- `studies/references/`: tracks you own, to measure.

Songs made from chat quote real people. Ask them before publishing one.
