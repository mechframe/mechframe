---
title: Install Kettle
summary: Kettle plugs into your computer and boils water when a program asks. You set it up once.
menu: Install
---

## What you need {#need}

- Python 3.12 or newer
- A kettle with a USB port, such as the [Whistle](parts/whistle.md)
- Later, to pour on time: a [timer](parts/timer.md#set-it)

## 1. Install it

Paste this into a terminal. On a Mac or Linux, type `python3` where it says `python`, here and below.

```bash
python -m pip install "kettle[usb] @ git+https://example.com/kettle/kettle"
```

## 2. Tell your computer about it

::: tabs Your computer
== Windows
Run this in the folder your recipes are in, or will go in.

```powershell
kettle add --port COM3
```
== Mac or Linux
Save this as `kettle.json` in your home folder, and put the kettle's port in it.

```json
{
  "kettle": {
    "port": "/dev/ttyUSB0",
    "fill": 1.2
  }
}
```
:::

::: careful
Fill it first. An empty kettle that's asked to boil turns itself off, and says so with three clicks.
:::

## 3. Ask for a cup

Say it the way you'd say it to a person. For example:

::: say
Boil enough water for two cups of green tea,
and stop at 80 degrees.
:::

Kettle says what it's about to do first. Nothing gets hot until you say yes.
