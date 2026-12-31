# Install, update, go back

> [!WARNING]
> **This has been installed on one real player so far**, on December 30, 2026. It works there. The ways back were tried in an emulator only. Changing the firmware is at your own risk, and never do it before a gig.
>
> There is nothing to download yet either. This page is ready for the day there is.

You put it on the way you put on any update from Pioneer DJ: a file on a USB stick. What a player runs is replaced, your sticks and your music are not touched.

## What you need

- An **XDJ-1000MK2**. No other model.
- Pioneer DJ's **official update to version 1.45** for it, the file `XDJ1KMK2.UPD`. **Keep it: it is your way back.**
- A **USB stick in the FAT32 format**. Not the one with your music.
- A computer with macOS, Windows or Linux, and a browser.
- Mains power that nobody will switch off for ten minutes.

**To make a stick FAT32.** This erases everything on it:

| | |
|---|---|
| macOS | Disk Utility, View → Show All Devices, choose the stick itself, Erase, format **MS-DOS (FAT)**, scheme **Master Boot Record** |
| Windows | In the Explorer, right click on the stick, Format, file system **FAT32**. Offered for sticks up to 32 GB |
| Linux | In Disks (GNOME) or another partition tool: one partition, type **FAT** |

## Before you start

1. If your player is not on 1.45 yet, install the official update first, and check that everything works. UTILITY shows the version.
2. Put the **official** `XDJ1KMK2.UPD` on a second stick, or have it ready on the computer. If anything goes wrong, you want it at hand.

## Make the file

Pioneer DJ's firmware cannot be handed out here, so you make the new one yourself, out of your official file:

1. Open the patcher, `xdj-1000mk2-enhanced.html`, with a double click. It is a page that works on your computer, without the internet.
2. Give it the official `XDJ1KMK2.UPD`, or the ZIP it came in. It takes a few seconds.
3. Save the new `XDJ1KMK2.UPD` on the FAT32 stick, not in a folder.

The patcher takes the official 1.45 only, and checks its own result: you get the very file that was tested, or none.

> [!IMPORTANT]
> The name has to be exactly `XDJ1KMK2.UPD`. Browsers like to call a second download `XDJ1KMK2 (1).UPD`, and the player does not see that one.
>
> Both files have the same name. Label your sticks, or you will not know which is which.

## Install it

1. Switch the player **off**. Take out other sticks and unplug the LINK cable.
2. Put the stick in the USB port on top.
3. Hold **LOOP IN** and **RELOOP/EXIT**, and switch the player on. Let go when the screen shows something.
4. It says `MAIN Ver1.45 -> Ver1.46`, with a bar that fills. **Do not switch it off and do not pull the stick out.** In the emulator it takes about two and a half minutes. The bar for `PANEL` is full at once: that part has nothing new.
5. When it says `Firmware update is complete. Turn the power off/on before using.`, switch it off, take the stick out and switch it on.

![The bar that fills, and the message at the end](update.png)

If it says `Connect USB storage device into top USB port.` and stays there, pull the stick out, wait five seconds and put it back in. Still nothing? Check the name of the file, that it is not in a folder, and that the stick is FAT32.

The number is 1.46 only there: the player takes an update when its number is higher. Afterwards the start-up screen says **Ver 1.45 Enhanced**, and the original's UTILITY shows **1.45 E4** in its last line (the player's SHORTCUT button, PLAYER, UTILITY): Pioneer DJ's 1.45, and the fourth version of Enhanced.

### The first minutes

Try it at home before you trust it: a few tracks from start to end, CUE and PLAY, hot cues, a loop, the touch buttons, headphones on. Then a long session. If something is wrong, [tell me](https://github.com/htsss75/xdj-1000mk2-enhanced/issues), with a photo of the screen.

## Update to a newer Enhanced

The same way, over the one you have: make the new file with the new patcher, always out of the **official 1.45**, and install it. There is no need to go back first, and your settings stay.

You can also put an older Enhanced over a newer one. Enhanced installs any update you give it, whatever its number.

If Pioneer DJ ever brings out a version after 1.45, it installs over Enhanced and replaces it.

## Go back to the original

| What happens | What to do |
|---|---|
| **You want the original screens for tonight** | Hold **SHORTCUT** while the player starts. They stay until you switch it off. Nothing is changed |
| **You want the original firmware back** | Install the official `XDJ1KMK2.UPD` exactly as above, with LOOP IN and RELOOP/EXIT. The screen says `MAIN Ver1.45 -> Ver1.45` |
| **The power went off, or the stick was pulled out, during an update** | See the red screen below |
| **The screen is red and says `MAIN CPU ERROR`** | This is Pioneer DJ's own rescue program. Put in a stick with an `XDJ1KMK2.UPD`, the official one or Enhanced, without holding any button. It says `Please wait...` and the screen goes slowly through all colours, for about three minutes. When it is blue and says `Firmware update is complete.`, switch it off and on |

![The rescue program: red when it needs a stick, blue when it is done](update-rescue.png)

After the official update the player is as it was before: in the emulator its firmware is the same as Pioneer DJ's, to the last byte. Hot cues, playlists and everything else on your sticks stay as they are.

### What is never touched

An update replaces the main program only. The small program that starts the player and the rescue program behind the red screen are Pioneer DJ's, and neither this update nor theirs writes over them. That is why an update that was cut short can be done again.

### The one thing nobody can promise

If a firmware is complete but stops before it looks at the two buttons, neither way back would start. That is why nothing of Enhanced runs before that point except one small part that waits. It has never happened in the emulator, nor on the one real player that has it. That is still very few players: this is the risk you take.
