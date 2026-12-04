# Licensing and redistribution

The standalone source code was copied from the Sensitivity Analysis BPS
repository, which had no root `LICENSE` file in the inspected worktree. This
package does not assign a license to that source code. Obtain the right to
redistribute the source and choose a package license before publishing the
`configuration-g` branch.

The bundled CallCenter model pair is from Zenodo record
[10.5281/zenodo.12126071](https://doi.org/10.5281/zenodo.12126071), whose
metadata declares Apache-2.0. The license text and attribution notice are
included in [`models/CallCenter/`](models/CallCenter/).

Other historical models are not bundled because redistribution permission
for those exact files was not established. Their source pointers, known hashes,
and retrieval limitations are documented in
[`models/model_manifest.json`](models/model_manifest.json). The DAS-RP
repository does not declare a license in its inspected source; its Sepsis,
BPIC 2019, and Road Traffic Fines models are therefore not redistributed.

Python and JavaScript dependencies are installed separately; their own
licenses and notices apply. The installed `pix-framework` 0.13.17 and
`simod` 5.1.6 distributions include Apache-2.0 license texts. The inspected
`prosimos` 2.0.6 distribution did not include a license file or declare a
license in its installed metadata. Its redistribution and use terms should
be confirmed with its maintainers; do not assume that downloading from PyPI
grants a particular license. The other transitive dependencies also need
license review before publication or redistribution of their binaries.

Some packaged historical audit and provenance records contain local paths.
Do not publish those records unchanged. If preparing redacted derivative
records, preserve the original records privately, identify each derivative,
and record both original and derivative checksums; a redacted record is not
the byte-identical authenticated original.
