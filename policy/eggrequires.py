#
# Copyright (c) SAS Institute Inc.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#


import importlib
import itertools
import os
import re

from conary.build import packagepolicy
from conary.deps import deps
from conary.lib import util
from conary.lib import fixedglob

# copied from pkgconfig.py
if hasattr(packagepolicy, '_basePluggableRequires'):
    _basePluggableRequires = packagepolicy._basePluggableRequires
else:
    # Older Conary. Make the class inherit from object; this policy
    # will then be ignored.
    _basePluggableRequires = object

def _safeName(name):
    # same normalisation as pkg_resources.safe_name; case is kept
    return re.sub('[^A-Za-z0-9.]+', '-', name)


def parseEggRequires(text, warn=None):
    """
    Parse the text of an egg-info requires.txt into (mandatory, optional)
    lists of project names, like pkg_resources' dist.requires() and
    dist.requires(dist.extras) did.

    Requirements before the first section header are mandatory. Those in
    [extra] sections are optional (minus any also mandatory). A
    [:marker] section is evaluated against the running interpreter and
    merged into the mandatory list; [extra:marker] likewise but stays
    optional. Inline "; marker" suffixes are not evaluated, as before.
    Unparseable lines are warned about and skipped.
    """
    from packaging.markers import InvalidMarker, Marker
    from packaging.requirements import InvalidRequirement, Requirement

    mandatory = []
    optional = []
    target = mandatory
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        if line.startswith('[') and line.endswith(']'):
            extra, _, marker = line[1:-1].partition(':')
            target = optional if extra.strip() else mandatory
            if marker.strip():
                try:
                    if not Marker(marker.strip()).evaluate():
                        target = []
                except InvalidMarker:
                    if warn:
                        warn('invalid marker in requires.txt: %s', line)
                    target = []
            continue
        try:
            name = Requirement(line).name
        except InvalidRequirement:
            if warn:
                warn('invalid requirement in requires.txt: %s', line)
            continue
        target.append(_safeName(name))
    optional = [x for x in optional if x not in mandatory]
    return mandatory, optional


class EggRequires(_basePluggableRequires):
    r"""
    NAME
    ====

    B{C{r.EggRequires()}} - Extract dependency information out of
    egg-info requires.txt files.

    SYNOPSIS
    ========

    C{r.EggRequires([I{filterexp}] || [I{exceptions=filterexp}])}

    DESCRIPTION
    ===========

    The C{r.EggRequires()} policy parses pkg-config files and extracts
    dependency information.

    This policy is a sub-policy of C{r.Requires}. It inherits
    the list of exceptions from C{r.Requires}. Under normal
    circumstances, it is not necessary to invoke this policy
    explicitly; call C{r.Requires} instead. However, it may be useful
    to exclude some of the files from being scanned only by this
    policy, in which case using I{exceptions=filterexp} is possible.

    EXAMPLES
    ========

    C{r.EggRequires(exceptions='.*/foo[^/]\.egg-info/requires.txt')}

    Disables the requirement extraction for foo's egg-info.
    """

    invariantinclusions = [r'%(libdir)s/python.*\.egg-info/requires.txt',
            r'%(prefix)s/lib/python.*\.egg-info/requires.txt']

    def __init__(self, *args, **kw):
        self._checkedForPythonSetupTools = False
        packagepolicy._basePluggableRequires.__init__(self, *args, **kw)

    def _checkForPythonSetupTools(self, fullpath):
        self.transitiveBuildRequires = self.recipe._getTransitiveBuildRequiresNames()
        if 'python-setuptools:python' not in self.transitiveBuildRequires:
            self.recipe.reportMissingBuildRequires('python-setuptools:python')
            if 'local@local' in self.recipe.macros.buildlabel:
                logFn = self.warn
            else:
                logFn = self.error
            logFn("add 'python-setuptools:python' to buildRequires to inspect %s", fullpath)
            return False
        # do not recommend removing 'python-setuptools:python' from buildReqs
        try:
            self.recipe.reportExcessBuildRequires('python-setuptools:python')
        except AttributeError:
            # older conary
            pass
        return True

    def _parseEggRequires(self, path, fullpath):
        if not self._checkedForPythonSetupTools:
            # The recipe check only reports a missing buildRequires; parsing
            # needs the packaging module, not setuptools.
            self._checkForPythonSetupTools(path)
            self._checkedForPythonSetupTools = True
            try:
                importlib.import_module('packaging.requirements')
                self._havePackaging = True
            except ImportError:
                self._havePackaging = False
                self.warn('cannot import packaging; not inspecting %s',
                          fullpath)
        if not self._havePackaging:
            return [], []
        with open(fullpath, encoding='utf-8', errors='replace') as f:
            text = f.read()
        return parseEggRequires(text, warn=self.warn)

    def addPluggableRequirements(self, path, fullpath, pkgFiles, macros):
        mandatoryReqs, optionalReqs = self._parseEggRequires(path, fullpath)
        filesRequired = []
        for req in itertools.chain(mandatoryReqs, optionalReqs):
            candidatePrefs = [
                '%(destdir)s%(libdir)s/python*/',
                '%(destdir)s%(prefix)s/lib/python*/',
                '%(destdir)s%(libdir)s/python*/site-packages/',
                '%(destdir)s%(prefix)s/lib/python*/site-packages/',
                '%(libdir)s/python*/',
                '%(prefix)s/lib/python*/',
                '%(libdir)s/python*/site-packages/',
                '%(prefix)s/lib/python*/site-packages/',
                    ]
            candidateFileNames = [(x + req + '*.egg-info/PKG-INFO') % macros \
                    for x in candidatePrefs]
            candidateFiles = [fixedglob.glob(x) for x in candidateFileNames]
            candidateFiles = [x[0] for x in candidateFiles if x]
            if candidateFiles:
                filesRequired.append(candidateFiles[0])
            else:
                if req in mandatoryReqs:
                    self.warn('Python egg-info for %s was not found', req)

        for fileRequired in filesRequired:
            troveName = None
            if fileRequired.startswith(macros.destdir):
                # find requirement in packaging
                fileRequired = util.normpath(os.path.realpath(fileRequired))
                fileRequired = fileRequired[len(util.normpath(macros.destdir)):]
                autopkg = self.recipe.autopkg
                troveName = autopkg.findComponent(fileRequired).getName()
            else:
                troveName = self._enforceProvidedPath(fileRequired,
                                                      fileType='egg-info',
                                                      unmanagedError=True)
            if troveName:
                self._addRequirement(path, troveName, [], pkgFiles,
                                     deps.TroveDependencies)
