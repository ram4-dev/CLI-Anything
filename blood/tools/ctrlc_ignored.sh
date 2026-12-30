#!/bin/sh
# The Ctrl-C test program with SIGINT ignored from the start, to prove the aborting tests fail without the piece.
trap '' INT
exec "$@"
