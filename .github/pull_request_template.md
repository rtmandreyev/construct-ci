## What this changes

## Why

## How it was verified

- [ ] `python3 -m unittest discover -s construct_hologram -t . -p 'test_*.py'` (paste the final line)
- [ ] Every example and golden still passes `check`
- [ ] A visual change: `review` run and the images read; a before/after still attached
- [ ] Prompts regenerated if `prompts.py` changed (`python3 construct_hologram/cli.py prompts --out construct_hologram/prompts`)
- [ ] No third-party dependency added
- [ ] Docs and CHANGELOG updated where behaviour changed

A construct for the database (`database/<id>/`, [docs/DATABASE.md](../docs/DATABASE.md)):

- [ ] `python3 scripts/database.py check <id>` passes (paste the final line)
- [ ] `entry.json` read and completed: author, curated `group` for a single construct, model, tier and rounds, period and place where they apply
- [ ] Every photograph in `refs/` is mine or openly licensed, with its licence in `photos`
- [ ] I agree the entry is released under CC BY 4.0 and may be used to train models (or it names another licence,
      carries its LICENSE and says `"training": false`)

## Anything deliberately not done

## Sign-off

Every commit carries `Signed-off-by: Your Name <you@example.org>` (`git commit -s`): you certify the
[Developer Certificate of Origin](https://developercertificate.org/) for this contribution (CONTRIBUTING.md).
