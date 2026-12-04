# Worlds in Hermes, step by step

A construct is one thing understood: its parts at their real sizes, how each is known, how it opens. A **world** puts
whole constructs together in one place: your Vespa under your house, a synthesizer on its table, a ship far off in
the sky; or a street, a market square, a game level. Each construct keeps its own parts, record and
joints, and the world checks what overlaps, what runs into the house it stands in, and what stands where a door opens.

This page walks through worlds in Hermes Desktop, from opening one that ships to making one from a picture. It ends
with two worlds made from a single picture each, in masterpiece mode:
[Rain Harbour](../../examples/worlds/rain-harbour/) (a game level from a concept picture) and
[Stortorget](../../examples/worlds/stortorget/) (a real square in Stockholm from a photograph).

<p align="center">
  <img src="../../examples/worlds/rain-harbour/hero.jpg" width="49%" alt="Rain Harbour: a wet night street between towers, neon signs in English and Chinese, a yellow car">
  <img src="../../examples/worlds/stortorget/hero.jpg" width="49%" alt="Stortorget: the red and orange gabled houses of Stockholm's old square above rows of red market stalls and a lit Christmas tree">
</p>
<p align="center"><sub>Rain Harbour and Stortorget, each made in Hermes from one picture.</sub></p>

## Set it up

```bash
hermes plugins install rtmandreyev/construct#hermes/construct
hermes plugins enable construct
```

Restart the gateway and turn the Desktop half on in **Capabilities → Plugins**. Worlds need nothing more.
[What the plugin does and touches](../../hosts/hermes/construct/README.md)

## 1. Open a world that ships

**Constructs → Worlds** lists your worlds and the ones that ship: [the shed](https://rtmandreyev.github.io/construct/worlds/the-shed/) with the Samba and the Vespa;
[the Villa Savoye lived in](https://rtmandreyev.github.io/construct/worlds/villa-savoye-lived-in/); [a street of landmarks](https://rtmandreyev.github.io/construct/worlds/a-street-of-landmarks/); [KESTREL at Saturn](https://rtmandreyev.github.io/construct/worlds/kestrel-at-saturn/);
[Rain Harbour](https://rtmandreyev.github.io/construct/db/worlds/rain-harbour/); [Stortorget](https://rtmandreyev.github.io/construct/db/worlds/stortorget-at-christmas/). Each also opens in a browser from the gallery. Open one and it builds live in
the chat, assembling piece by piece.

<p align="center"><img src="../media/worlds/hermes-worlds-tab.png" width="90%" alt="The Worlds tab on the Constructs page: a card for each world with its picture, its placements and an Open button"></p>

<p align="center"><img src="../media/worlds/hermes-world-card.png" width="90%" alt="The Villa Savoye, lived in, opened from the Worlds tab: its card in the solid view looking into the salon, the Eames chair and the studio table with SERUM, and the card's Arrange, Views, Provenance, Solid and Export controls"></p>
<p align="center"><sub>The Villa Savoye, lived in, as it ships, opened from the Worlds tab: Solid (S), the Salon view.</sub></p>

- **Views…** on the card lists the world's views: the whole, the views the world names ("by the door", "the car
  close"), and each placement.
- **Provenance** (P) colours every part by how it is known, across the whole world: traced from plans, measured,
  seen in photos, designed.
- **Solid** (S) shows it as a solid in its own colours. The light view keeps the house palette, so this is where a
  red house reads red.
- **Keys** (?) lists every key: fly with the arrows, double-click a part to focus on it, F skips the assembly.

## 2. Arrange it by hand

**Arrange** on the card turns the world into a table you can move things on, without calling a model:

- click a construct, then drag it onto anything: the ground, a floor, a table, a roof. What stands on it goes with
  it;
- **Shift**-drag or **Q / E** turn it 15° (Shift: 1°); **Turn 90°**; the arrows nudge it; **Lift / Lower** (Page Up /
  Down) for what hangs or flies; **Snap** keeps to a quarter-metre grid and 15° turns;
- **Duplicate** places another beside it; **Remove** takes it out; **Put back** undoes the moves since you last
  saved.

**Save** checks the world with your moves (overlaps, collisions, what stands on nothing), saves it and rebuilds it.
The world's log marks the moves as yours. **Undo last change** steps back one save.

<p align="center"><img src="../media/worlds/hermes-arrange.png" width="90%" alt="Arranging the Villa Savoye, lived in, in Hermes Desktop, in the solid view: the Eames chair chosen in the salon, moved 0.45 m and turned 45°, the Arrange bar with Save 1 change, Put back and Undo, and the chair's own bar with Turn 90°, Lift, Lower and Put back"></p>

## 3. Add a construct

**Add a construct** opens the library: your own constructs, the ones that ship and the gallery, with their pictures.
Pick one and it lands at its real size on a floor it fits on, or on clear ground in front, chosen and ready to drag
where it belongs. A construct's own card has **Place in a world** for the same thing from the other side.

<p align="center"><img src="../media/worlds/hermes-add-construct.png" width="90%" alt="Add a construct over the Villa Savoye, lived in: the Revox, the Braun and the Leica on their table above, and below it the library with a search box, filters by kind and source, and a grid of shipped constructs"></p>

## 4. Colour it, keep it tidy

**Finish** on the card: click a part in the solid view, pick its colour and what it is made of, for its whole material
(a car's paint, every panel of it), every part of its kind (all four tyres) or that part alone, then **Save colour**.
A repainted material says so in its name in exports (*Repainted by hand (was Freeborn Red)*). The repaint is written into that world's own copy of the
construct without calling a model. Your own construct and your other worlds are not touched, and **Undo last change**
puts it back. Exports and the Blender add-on take the new colour.

On the Worlds page, **More…** on a world:

- **Move to → A new folder** makes a folder of your own (My game, Client work); worlds go in and out of folders,
  and the ones that ship stay apart under *Worlds to start from*;
- **Archive** puts a world out of the way, folded under *Archived*, and nothing is deleted;
- **Delete for good**, on an archived world only, removes it and its builds after asking once more. The same goes
  for constructs on the Constructs page.

Each world and construct keeps its newest six builds by itself; **Keep only the newest**, above its Builds list,
clears the rest whenever you like.

## 5. Ask for one

A world can be asked for in plain words. Hermes uses `construct_world`: it makes the world, places each construct
on its surface (several at once), reads the world's warnings and fixes them, names the views, and shows each change
live.

> Put my Eames chair in the Villa's salon facing the terrace, my Revox, Braun and Leica on a table, the FJ62 and the DB5
> under the pilotis, and KESTREL far off over the roof.

Hermes finds the constructs by name in your projects, the ones that ship and the gallery (a gallery construct is
downloaded from Construct's own GitHub release, after you approve it in Hermes's prompt). It places them at real
size: KESTREL, 120 m long, hangs a kilometre and a half off over the roof, at the size it would look from there.

## 6. Take it elsewhere

**Picture** saves a still of the current view. The **Export** menu writes the whole world as one file, each placement
a named group, every joint working:

| Export | For |
| --- | --- |
| glTF (.glb) | Blender, Unity, Unreal, Godot, three.js |
| Godot game map | one static body with colliders for what stays put; every hinged or sliding part (doors, lids, hatches) moves on its own joint |
| FBX | Unity, Unreal, Maya (through Blender, if it is on the machine) |
| USDZ / USD | Reality Composer, Quick Look, Omniverse, Houdini (through Blender) |
| OBJ | plain meshes for other tools |

In Blender, the Construct add-on imports a `world.json` or the `.glb` with its build, metal and finish sliders.

<p align="center"><img src="../media/worlds/blender-villa-dusk.jpg" width="90%" alt="The Villa Savoye, lived in, in Blender at dusk: the Land Cruiser and the DB5 under its pilotis, KESTREL far off over the roof"></p>

## 7. A world from a picture, in masterpiece mode

Attach a picture (a photo of a real place, a concept painting, a sketch) and ask for a world from it. A world is made
to be used as it is, and it is a sandbox (you can move and rearrange its buildings), so every construct made for it
is made to a masterpiece's standard, seen from the main views or not, unless you say **fast**.

What a good request says, from the two below:

- **what the picture is** and what to build from it: the buildings, the props, the signs, the ground;
- **what to leave out** (people, the other cars, a container);
- **that the words are real:** signs in a real language that mean what they say, never letter-noise copied from a
  generated picture;
- **the views you want**, for a film or a level: the view from where the picture was taken, a close-up, a high view;
- **say the plan, then go on:** Hermes states the plan and its cost and starts without waiting;
- **for a real place, which kind:** "make me a world of …" or "make me a measured world of …" (each building on its
  real footprint at its measured height, from open data). Only "measured" or "not measured" chooses; otherwise, or
  with just "from these photos", Hermes asks once in its plan, naming the place it recognised.

What happens:

1. **The plan.** Hermes lists what the picture holds and what exists already, and decides the constructs worth
   making: each distinct thing once, placed as often as needed (one market stall placed 41 times). It says how many
   buildings that is and roughly how long; if that is more than you want, it offers a smaller area, never lighter
   buildings.
2. **Everything placed first.** Each building stands on its footprint at its height as a block, and the world's
   check is clean. The blocks are scaffolding: the report counts them until none is left. Figures that disagree
   between sources (three heights for one tower) never stop the work: Hermes builds the best-documented one with a
   band covering the others and tells you what it inferred.
3. **The constructs.** Every building, and every new construct, is built by its own subagent, in masterpiece
   rounds: a build, a packet of
   review pictures, a fresh critic, a recorded verdict, the fixes, until the stop rules (12 rounds; two in a row that
   do not beat the best, once nothing major is left; two hours of the builder's own time). Every building gets the full loop; only small repeated
   props a shorter one. Several builders run at once.
4. **The world.** Once every building is detailed, the world itself runs masterpiece rounds against the
   picture: one fresh critic a round judges the world's views beside the picture, and a round that loses puts the
   world and its constructs back. If a run stops at its time ceiling while still improving, you can give it more:
   `rounds extend 90`.
5. **The hand-over.** The world in the chat, live; what the last critic still found, word for word; what is
   documented and what is inferred.

Plan for a long run: each world below took most of a day of model time.

### A real place: a world, or a measured world

When Hermes recognises a real place, its plan names it (so you can check it is the right place) and asks once: "A
world, or a measured world?" **A world**, as the two worlds below were made: the pictures set the look, every
building is researched by name, the sizes found are graded by their source and only the rest inferred. **A measured
world**: the same rounds plus open footprints, heights and a short dossier per building, each building standing on
its real footprint, graded by what was measured, and checked against data held back where it exists (about an hour
or two more). The choice is kept with the world. At the end,
`explain` gives the report: how it was made, how sure the world and each building are, and the licences.

### Two worlds made this way

| | [Rain Harbour](../../examples/worlds/rain-harbour/) | [Stortorget](../../examples/worlds/stortorget/) |
| --- | --- | --- |
| From | a concept picture of a cyberpunk street | a photograph of Stockholm's old square at its Christmas market |
| For | a game level | a film set |
| Constructs | 21, placed 50 times | 13, placed 53 times (one stall, 41 times) |
| World rounds | 12 (the cap), final verdict good | 12 (the cap), final verdict improve (good at rounds 9 and 10) |
| Made by | GPT-6.1 Sol in Hermes | GPT-6.1 Sol in Hermes |

Each page has the request word for word, the plan, every construct's rounds, the world's rounds, what the last
critic still found, and what is documented against what is designed.

## Limits worth knowing

- A world places whole constructs; it does not merge them. To change a construct, change it in its own project, then
  `construct_world` op `refresh` brings the new version into the world.
- There is no wet or mirror surface yet, and nothing mounts on a wall: a cable fixed to a façade touches it, and the
  world says so.
- The light view keeps Construct's house palette for every construct, so colour is judged in the solid view.
- In a world, sizes no research found are worked out from the pictures, and each part says so: press **P**. A
  measured world puts each building on its measured footprint instead.

[Worlds, the reference](../WORLDS.md) · [What's new in 1.3](../NEW-IN-1.3.md)
