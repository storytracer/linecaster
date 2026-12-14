# cuda-compat-13.2

NVIDIA's CUDA 13.2 forward-compatibility libraries: the CUDA driver library (`libcuda`) of driver release 595 and
the compilers it loads (the PTX compiler, NVVM), as NVIDIA publishes them in the package `cuda-compat-13-2`. Named
first on the library path of one process, they let a program built with CUDA 13.2 run on a machine whose installed
NVIDIA driver supports only an older CUDA. A preset whose server is such a program requires it.

- **What it installs.** The files of one Debian package from NVIDIA's own repository
  (`developer.download.nvidia.com/compute/cuda/repos/ubuntu2404`, `sbsa` for aarch64 and `x86_64`), version
  595.112.13, unpacked as the package lays them out: seven libraries under `compat/usr/local/cuda-13.2/compat` and
  the license under `compat/usr/share/doc`. linecaster checks the package's SHA-256 and unpacks it itself; nothing
  of the package is run, and nothing is written outside linecaster's cache. The libraries do not depend on the
  distribution: the Ubuntu package is only where NVIDIA publishes them.
- **Sizes.** About 90 MB are downloaded (97 MB on x86_64) and 405 MB installed (420 MB on x86_64).
- **Whose terms.** The libraries are NVIDIA's, under the NVIDIA Driver License Agreement, which is in the package and
  which whoever installs the toolchain accepts; `linecaster toolchains install` says so before it downloads. It
  allows installing and using copies and does not allow passing them on, so linecaster holds and redistributes
  none of them: every machine downloads them from NVIDIA.
- **Where it is applied, and where not.** NVIDIA's documentation says that a compatibility package older than the
  installed driver is not supported (CUDA then fails to initialize: `CUDA_ERROR_SYSTEM_DRIVER_MISMATCH`, 803),
  that forward compatibility is meant for data-center GPUs, some RTX cards and Jetson boards (elsewhere:
  `CUDA_ERROR_COMPAT_NOT_SUPPORTED_ON_DEVICE`, 804), and that whoever loads the libraries should ask the system
  first. So the toolchain has a condition, and whatever requires it applies it only where the condition holds:
  - the machine's own driver supports a CUDA version **below 13.2** (asked of the machine's `libcuda.so.1`), and
  - CUDA **initializes** with the toolchain's `libcuda.so.1` on this machine, and then supports 13.2.

  On a machine whose driver already supports CUDA 13.2 or later, or that has no NVIDIA driver, the toolchain is
  not applied and need not be installed: the process runs with the machine's own libraries, as if nothing required
  it. Where the driver is older and CUDA does not initialize with the libraries (hardware they do not support),
  it is not applied either. Each time the decision is logged with its reason, and a run record names the toolchain
  with whether it applies on the launching machine: nothing is applied or left out silently.
- **Only the process that requires it** gets the libraries, first on its `LD_LIBRARY_PATH`; nothing else on the
  machine changes, and no other process of the run sees them.
- **How to update the pins.** The package's versions are in the repository's index (`Packages` beside the
  packages; `Filename` and `SHA256` of `cuda-compat-13-2`), one for each architecture; take the same version for
  both. Another CUDA release is another package (`cuda-compat-13-5`) and another toolchain, with its own
  `cuda_driver_below`. A changed entry is another hash and installs beside the old one, and every preset that
  requires it becomes another preset.
