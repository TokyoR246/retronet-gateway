# RetroNet Gateway

RetroNet Gateway is a historical web browsing gateway that allows vintage computers to browse archived websites without requiring those computers to communicate directly with the modern Internet.

A modern computer acts as a controlled HTTP proxy, archive retrieval system, compatibility renderer, and cache server.

The vintage computer communicates with RetroNet over an isolated LAN. The gateway retrieves archived content using modern HTTPS connections, transforms it into legacy-browser-compatible HTML/CSS, and returns it to the vintage browser over ordinary HTTP.

## Prerequisites

RetroNet Gateway requires Python 3.14.

## Installation

From the repository root, create a virtual environment and install the pinned dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows, activate the environment with `.venv\Scripts\activate` instead.

## Usage

With the virtual environment activated, start the gateway:

```bash
python -m app.main
```

More detailed usage instructions are pending.

## Contributing

The project is currently not open for contributions, but this may change in the future. Check back later.

## License

RetroNet Gateway uses separate licenses for its software and documentation:

- **Software:** The RetroNet Gateway source code is licensed under the [GNU Affero General Public License v3.0 or later (AGPL-3.0-or-later)](https://www.gnu.org/licenses/agpl-3.0.html). You are free to use, study, modify, and redistribute the software under the terms of this license. If you modify the software and make it available for use over a network, you must also make the corresponding source code available to its users, as required by the AGPL.
- **Documentation:** Project documentation, including written guides and original architecture diagrams, is licensed under the [Creative Commons Attribution 4.0 International License (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/). You are free to share and adapt this material, including for commercial purposes, provided appropriate attribution is given.

The full license texts are available in the repository:

- [`LICENSE`](LICENSE) - AGPL-3.0-or-later (software)
- [`LICENSE-DOCUMENTATION`](LICENSE-DOCUMENTATION) - CC BY 4.0 (documentation)

Third-party dependencies, assets, and other externally sourced materials may be subject to their own respective licenses and copyright terms.
