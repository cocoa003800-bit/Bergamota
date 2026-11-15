##
# Copyright (c) Microsoft Corporation.
# SPDX-License-Identifier: BSD-2-Clause-Patent
##

import datetime
import logging
import os
import uuid

from io import StringIO
from pathlib import Path

from edk2toolext.environment import shell_environment
from edk2toolext.environment.uefi_build import UefiBuilder
from edk2toolext.invocables.edk2_platform_build import BuildSettingsManager
from edk2toolext.invocables.edk2_pr_eval import PrEvalSettingsManager
from edk2toolext.invocables.edk2_setup import (RequiredSubmodule, SetupSettingsManager)
from edk2toolext.invocables.edk2_update import UpdateSettingsManager
from edk2toolext.invocables.edk2_parse import ParseSettingsManager
from edk2toollib.utility_functions import RunCmd

# ####################################################################################### #
#                                Common Configuration                                     #
# ####################################################################################### #
class CommonPlatform ():
    PackagesSupported = ("d2sPkg")
    ArchSupported = ("AARCH64")
    TargetsSupported = ("DEBUG", "RELEASE")
    Scopes = ('d2s', 'gcc_aarch64_linux', 'edk2-build')
    WorkspaceRoot = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    PackagesPath = (
        "Platforms/Samsung",
        "Common/Mu",
        "Common/Mu_OEM_Sample",
        "Mu_Basecore",
        "Silicon/Samsung",
        "Silicon/Silicium",
        "Silicium-ACPI",
        "Silicium-ACPI/Platforms/Samsung",
        "Silicium-ACPI/Silicon/Samsung"
    )

# ####################################################################################### #
#                         Configuration for Update & Setup                                #
# ####################################################################################### #
class SettingsManager (UpdateSettingsManager, SetupSettingsManager, PrEvalSettingsManager, ParseSettingsManager):

    def GetPackagesSupported (self):
        return CommonPlatform.PackagesSupported

    def GetArchitecturesSupported (self):
        return CommonPlatform.ArchSupported

    def GetTargetsSupported (self):
        return CommonPlatform.TargetsSupported

    def GetRequiredSubmodules (self):
        # The submodules are populated out-of-band: this workspace's paths are long enough that
        # `git submodule update` cannot clone into them (GIT_DIR exceeds MAX_PATH), so stuart must
        # not try to resolve them again. See tools/d2s-fetch-submodules.sh.
        return []

    def SetArchitectures (self, list_of_requested_architectures):
        unsupported = set(list_of_requested_architectures) - set(self.GetArchitecturesSupported())

        if (len(unsupported) > 0):
            errorString = ("Unsupported Architecture Requested: " + " ".join(unsupported))
            logging.critical (errorString)
            raise Exception (errorString)

        self.ActualArchitectures = list_of_requested_architectures

    def GetWorkspaceRoot (self):
        return CommonPlatform.WorkspaceRoot

    def GetActiveScopes (self):
        return CommonPlatform.Scopes

    def FilterPackagesToTest (self, changedFilesList: list, potentialPackagesList: list) -> list:
        build_these_packages = []
        possible_packages = potentialPackagesList.copy ()

        for f in changedFilesList:
            if "BaseTools" in f:
                if os.path.splitext(f) not in [".txt", ".md"]:
                    build_these_packages = possible_packages
                    break

            if "platform-build-run-steps.yml" in f:
                build_these_packages = possible_packages
                break

        return build_these_packages

    def GetPlatformDscAndConfig (self) -> tuple:
        return ("d2sPkg/d2s.dsc", {})

    def GetName (self):
        return "d2s"

    def GetPackagesPath (self):
        return CommonPlatform.PackagesPath

# ####################################################################################### #
#                         Actual Configuration for Platform Build                         #
# ####################################################################################### #
class PlatformBuilder (UefiBuilder, BuildSettingsManager):
    def __init__ (self):
        UefiBuilder.__init__ (self)

    def AddCommandLineOptions (self, parserObj):
        parserObj.add_argument('-a', "--arch", dest="build_arch", type=str, default="AARCH64", help="Optional - CSV of architecture to build. AARCH64 is used for PEI and DXE and is the only valid option for this platform.")

    def RetrieveCommandLineOptions (self, args):
        if args.build_arch.upper() != "AARCH64":
            raise Exception("Invalid Arch Specified.  Please see comments in DeviceBuild.py::PlatformBuilder::AddCommandLineOptions")

    def GetWorkspaceRoot (self):
        return CommonPlatform.WorkspaceRoot

    def GetPackagesPath (self):
        result = [ shell_environment.GetBuildVars().GetValue("FEATURE_CONFIG_PATH", "") ]

        for a in CommonPlatform.PackagesPath:
            result.append(a)

        return result

    def GetActiveScopes (self):
        return CommonPlatform.Scopes

    def GetName (self):
        return "d2sPkg"

    def GetLoggingLevel (self, loggerType):
        return logging.INFO
        return super().GetLoggingLevel(loggerType)

    def SetPlatformEnv (self):
        logging.debug ("PlatformBuilder SetPlatformEnv")

        self.env.SetValue ("PRODUCT_NAME", "d2s", "Platform Hardcoded")
        self.env.SetValue ("ACTIVE_PLATFORM", "d2sPkg/d2s.dsc", "Platform Hardcoded")
        self.env.SetValue ("TARGET_ARCH", "AARCH64", "Platform Hardcoded")
        self.env.SetValue ("TOOL_CHAIN_TAG", "CLANGPDB", "set default to clangpdb")
        self.env.SetValue ("EMPTY_DRIVE", "FALSE", "Default to false")
        self.env.SetValue ("RUN_TESTS", "FALSE", "Default to false")
        self.env.SetValue ("SHUTDOWN_AFTER_RUN", "FALSE", "Default to false")
        self.env.SetValue ("BLD_*_BUILDID_STRING", "Unknown", "Default")
        self.env.SetValue ("BUILDREPORTING", "TRUE", "Enabling build report")
        self.env.SetValue ("BUILDREPORT_TYPES", "PCD DEPEX FLASH BUILD_FLAGS LIBRARY FIXED_ADDRESS HASH", "Setting build report types")
        self.env.SetValue ("BLD_*_MEMORY_PROTECTION", "TRUE", "Default")
        self.env.SetValue ("BLD_*_SHIP_MODE", "FALSE", "Default")
        self.env.SetValue ("BLD_*_ENABLE_SECUREBOOT", self.env.GetValue("ENABLE_SECUREBOOT"), "Default")
        self.env.SetValue ("BLD_*_FD_BASE", self.env.GetValue("FD_BASE"), "Default")
        self.env.SetValue ("BLD_*_FD_SIZE", self.env.GetValue("FD_SIZE"), "Default")
        self.env.SetValue ("BLD_*_FD_BLOCKS", self.env.GetValue("FD_BLOCKS"), "Default")

        return 0

    def PlatformPreBuild (self):
        # EDK2's GenSec never creates the directory for its -o output, and the BaseTools build
        # used here does not create Build/<pkg>/<mode>_CLANGPDB/FV/Ffs/<GUID><NAME>/ either, so
        # every section step dies with "GenSec: ERROR 0001: Error opening file for writing".
        # tools/d2s-secwrap.c wraps the real GenSec: it creates those directories and forwards.
        # This runs after stuart setup/update, which re-extracts the BaseTools package and would
        # otherwise undo the replacement.
        import glob
        import shutil

        repo_root = CommonPlatform.WorkspaceRoot
        while repo_root and not os.path.isdir (os.path.join (repo_root, "tools", "toolchain")):
            parent = os.path.dirname (repo_root.rstrip ("/\\"))
            if parent == repo_root:
                break
            repo_root = parent
        wrapper = os.path.join (repo_root, "tools", "toolchain", "shim", "GenSec.exe")
        if not os.path.isfile (wrapper):
            logging.warning ("GenSec wrapper not found at %s; section steps may fail", wrapper)
            return 0

        pattern = os.path.join (CommonPlatform.WorkspaceRoot, "Mu_Basecore", "BaseTools", "Bin",
                                "Mu-Basetools_extdep", "Windows-*", "GenSec.exe")
        for target in glob.glob (pattern):
            real = os.path.join (os.path.dirname (target), "GenSec_real.exe")
            if not os.path.isfile (real):
                shutil.copyfile (target, real)
            shutil.copyfile (wrapper, target)
            logging.info ("GenSec wrapper installed at %s", target)

        # The module makefiles write FFS sections into FV/Ffs/<GUID><NAME>/ and never create that
        # directory; only the FV stage does, which runs after the modules. Pre-create them from the
        # FDF's INF list so no section step depends on ordering.
        import re

        workspace = CommonPlatform.WorkspaceRoot
        fdf_path = os.path.join (workspace, "Platforms", "Samsung", "d2sPkg", "d2s.fdf")
        ffs_root = os.path.join (workspace, "Build", "d2sPkg", "RELEASE_CLANGPDB", "FV", "Ffs")
        packages_path = [workspace] + [os.path.join (workspace, p) for p in CommonPlatform.PackagesPath]

        def find_inf (rel):
            for base in packages_path:
                candidate = os.path.join (base, rel.replace ("/", os.sep))
                if os.path.isfile (candidate):
                    return candidate
            return None

        created = 0
        pending = [fdf_path]
        seen = set ()
        while pending:
            current = pending.pop ()
            if current in seen or not os.path.isfile (current):
                continue
            seen.add (current)
            for line in open (current, encoding="utf-8", errors="ignore"):
                text = line.split ("#", 1)[0].strip ()
                inc = re.match (r"!include\s+(\S+)", text)
                if inc:
                    pending.append (os.path.join (os.path.dirname (current), inc.group (1)))
                    continue
                m = re.match (r"INF\s+(\S+\.inf)", text, re.IGNORECASE)
                if not m:
                    continue
                inf = find_inf (m.group (1))
                if inf is None:
                    continue
                body = open (inf, encoding="utf-8", errors="ignore").read ()
                guid = re.search (r"FILE_GUID\s*=\s*([0-9A-Fa-f-]{36})", body)
                name = re.search (r"BASE_NAME\s*=\s*(\S+)", body)
                if not guid or not name:
                    continue
                target_dir = os.path.join (ffs_root, guid.group (1) + name.group (1))
                if not os.path.isdir (target_dir):
                    os.makedirs (target_dir, exist_ok=True)
                    created += 1
        logging.info ("pre-created %d FFS output directories", created)

        return 0

    def PlatformPostBuild (self):
        return 0

    def FlashRomImage (self):
        return 0

if __name__ == "__main__":
    import argparse
    import sys

    from edk2toolext.invocables.edk2_platform_build import Edk2PlatformBuild
    from edk2toolext.invocables.edk2_setup import Edk2PlatformSetup
    from edk2toolext.invocables.edk2_update import Edk2Update

    SCRIPT_PATH = os.path.relpath (__file__)

    parser = argparse.ArgumentParser (add_help=False)

    parse_group = parser.add_mutually_exclusive_group()

    parse_group.add_argument ("--update", "--UPDATE", action='store_true', help="Invokes stuart_update")
    parse_group.add_argument ("--setup",  "--SETUP",  action='store_true', help="Invokes stuart_setup")

    args, remaining = parser.parse_known_args()

    new_args = ["stuart", "-c", SCRIPT_PATH]
    new_args = new_args + remaining

    sys.argv = new_args

    if args.setup:
        Edk2PlatformSetup().Invoke()
    elif args.update:
        Edk2Update().Invoke()
    else:
        Edk2PlatformBuild().Invoke()
