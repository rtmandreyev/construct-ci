# The construct database

Every construct that passes Construct's checks, each in its own folder with its record. It is the
[Construct site](https://rtmandreyev.github.io/construct/): every entry has a page there with its stills, its record and
its live construct, and the entries marked `featured` make up the site's gallery view.

Worlds are in `worlds/<id>/`, each with its own constructs in `members/`; a world names the single entries it places
instead of copying them, so every construct is here once.

Each `<id>/` folder holds `scene.json`, its finish map `scene.materials.json` when it has one, `entry.json` (who made
it, the required curated `group` for a single construct, the licence, the model, tier and rounds, the critic's verdict
and scores, period, place, sources, photographs),
one or two stills, `defects.md` when a solid-view warning stays for a reason, and `refs/` with reference photographs
and their licences. Entries are under [CC BY 4.0](LICENSE) unless an entry says otherwise, and may be used to train
models. The proprietary entries (`"licence": "proprietary"`: the author's own projects: the LYRA studio, the Kagerō,
The Complex, CANTICLE's hall and the album film Uneen:Seen) are all rights reserved under [LICENSE-PROPRIETARY](LICENSE-PROPRIETARY):
viewable on the site, not for reuse or training. Their scene files are not in this repository: they are in a private
folder (`CONSTRUCT_PRIVATE_DB`, default `~/construct-private-db`), and this folder holds only their record and stills
([docs/DATABASE.md](../docs/DATABASE.md#licence)).

Add yours by pull request: [docs/DATABASE.md](../docs/DATABASE.md) and [CONTRIBUTING.md](../CONTRIBUTING.md#the-construct-database).

```sh
python3 scripts/database.py add path/to/your-project --author "Your Name" --group "Buildings and places" --model "the model that made it"
python3 scripts/database.py check your-project
```
