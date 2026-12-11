#!/bin/bash
# Give bootc's logically bound image storage the SELinux labels of podman's own store. A disk built
# with bootc-image-builder leaves /sysroot/ostree/bootc/storage unlabeled_t, so containers run from
# it cannot load their libraries, and the policy has no rule for the path, so restorecon does not
# help. /sysroot is read-only on an image mode host; it is remounted read-write only inside this
# script's own mount namespace, as bootc does. Layers pulled later inherit the labels.
set -euo pipefail
unshare -m /bin/bash -euo pipefail -c '
src=/var/lib/containers/storage
dst=/sysroot/ostree/bootc/storage
mount -o remount,rw /sysroot
chcon --reference="$src" "$dst"
for e in "$dst"/*; do
  name=$(basename "$e")
  if [ -e "$src/$name" ]; then
    chcon -R --reference="$src/$name" "$e"
  else
    chcon -R --reference="$src" "$e"
  fi
done
'
