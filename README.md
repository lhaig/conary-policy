# Conary Policy

This is a fork of conary-policy ported to Python 3 (branch `main`; the original
Python 2 code is kept unchanged on `master`), for use with the Python 3 port of
Conary at https://github.com/lhaig/conary. It is modified from the original
work of SAS Institute Inc. (formerly rPath, Inc.); every change is recorded in
this repository's git history. The original copyright notices are kept, and the
code remains under the Apache License, Version 2.0 (see `LICENSE`). This fork
is not affiliated with or endorsed by SAS Institute Inc. or rPath.

This repository holds the default set of build-time policies used by Conary.
Policies are pluggable actions executed in the last phase of a Conary build to
inspect and modify the state of the package according to predetermined rules.
These rules may normalize the package in order to conform to particular
filesystem layouts, scan for provided and required dependencies, and check for
fatal problems or broken linkages.

For more information about policies in general, see doc/PluggablePolicy

The testsuite for conary-policy is found in the [conary repository](https://github.com/sassoftware/conary).
