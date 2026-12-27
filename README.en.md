## FeelUOwn - feel your own

[简体中文](README.md) | [English](README.en.md)

[![Documentation Status](https://readthedocs.org/projects/feeluown/badge/?version=latest)](http://feeluown.readthedocs.org)
[![Build Status](https://github.com/feeluown/feeluown/actions/workflows/build.yml/badge.svg?branch=master)](https://github.com/feeluown/FeelUOwn)
[![Coverage Status](https://coveralls.io/repos/github/feeluown/FeelUOwn/badge.svg)](https://coveralls.io/github/feeluown/FeelUOwn)
[![PyPI](https://img.shields.io/pypi/v/feeluown.svg)](https://pypi.python.org/pypi/feeluown)
[![python](https://img.shields.io/pypi/pyversions/feeluown.svg)](https://pypi.python.org/pypi/feeluown)

FeelUOwn is a stable, user-friendly, and highly customizable music player. [Watch the demo](https://www.bilibili.com/video/av46787694/)

<p align="center">
  <img width="67%" alt="Faye Wong’s artist page in the FeelUOwn main window on macOS" src="https://raw.githubusercontent.com/feeluown/FeelUOwn/5833ddb8fc34fc6afa88152449bf37028c15161a/5.2/main.png">
  <img width="31%" alt="FeelUOwn mini player showing 你快乐所以我快乐 by Faye Wong" src="https://raw.githubusercontent.com/feeluown/FeelUOwn/5833ddb8fc34fc6afa88152449bf37028c15161a/5.2/mini.png">
</p>

### Features

- Stable and Easy to Use:
  - One-click installation, packages available for all popular platforms (e.g., Arch Linux, Windows, macOS, etc.)
  - Plugins for various media resource platforms, making full and reasonable use of free resources across the web (e.g., YouTube Music, etc.)
  - Comprehensive basic features, such as desktop lyrics, intelligent resource replacement, multiple quality selection, NowPlaying protocol, etc.
  - Core modules have good test coverage, and core interfaces maintain good backward compatibility
  - For AI radio and playlists from natural language, install FeelUOwn via Python with the `ai` extra and [configure the built-in assistant](docs/source/fuorc.rst#内置-ai-助手配置)
- High Playability:
  - Provides an interactive control protocol based on TCP
  - Use the experimental MCP server to search, play, pause and skip songs from a connected assistant
  - The [FeelUOwn skill](skills/feeluown/SKILL.md) covers playback controls and [radio programs](skills/feeluown/references/radio.md) that keep playing after the chat closes
  - Text-based playlists, easy to share with friends and sync across devices
  - Supports Python-based configuration file `.fuorc`, similar to `.vimrc` and `.emacs`

### Quick Start

Install FeelUOwn and its extensions with one command using your system package manager!

For Arch Linux and macOS, you can install it as follows:
```sh
# Arch Linux
yay -S feeluown          # Install the stable version; the latest version package is named feeluown-git
yay -S feeluown-netease  # Install other extensions as needed
yay -S feeluown-ytmusic
yay -S feeluown-bilibili

# macOS (It is recommended to first try downloading the pre-built package from the Release page!)
brew tap feeluown/feeluown
brew install feeluown --with-battery # Install FeelUOwn and extensions
feeluown genicon                     # Generate a FeelUOwn icon on the desktop
```

Windows and macOS users can download pre-built binaries from the Release page.
Linux distributions such as Gentoo, NixOS, Debian, openSUSE, etc. also support installation via their system package managers!
For details, please refer to the documentation: https://feeluown.readthedocs.io/, and you're also welcome to join the developer/user [community](https://t.me/joinchat/H7k12hG5HYsGy7RVvK_Dwg).

### Disclaimer

FeelUOwn (hereinafter referred to as “the Software”) is a personal media resource playback tool. All functions and materials provided by the Software may not be used for any commercial purposes. Users are free to choose whether to use the software provided by this product. If a user downloads, installs, and uses the Software, it indicates that the user trusts the software author. The software author is not liable for any form of loss or damage to the user or others for any reason during the use of the Software.

Any organization or individual that believes that the functions provided by the Software may infringe on their legitimate rights and interests should promptly provide written feedback to the FeelUOwn organization, along with identification, proof of ownership, and detailed evidence of infringement. Upon receipt of the above legal documents, the FeelUOwn organization will remove the alleged infringing content as soon as possible. (Contact: yinshaowen241 [at] gmail [dot] com)
