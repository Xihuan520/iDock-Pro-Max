#!/usr/bin/env bash
set -euo pipefail

REPO="Xihuan520/iDock-Pro-Max"
TAG="mirror-archive-20270101-040057"
RUN_DIR="$(cat /home/user/iDock-Pro-Max-mirror-latest.path)"
CHAT_REPORT="/home/user/Doubao/chats/38463010726327298/iDock-Pro-Max-mirror-report"
STAMP="$(date +%Y%m%d-%H%M%S)"
OUT="/home/user/iDock-Pro-Max-complete-run-${STAMP}.tar.gz"
MANIFEST="${RUN_DIR}/MANIFEST-SHA256-${STAMP}.txt"
TMP_MAN="/tmp/idock-manifest-${STAMP}.txt"

mkdir -p "${RUN_DIR}/automation-scripts"
cp -a /home/user/mirror-automation/idock_upload_complete_snapshot.sh \
      "${RUN_DIR}/automation-scripts/"

echo "[1/6] Generate per-file SHA256 manifest: ${MANIFEST}"
(
  cd "${RUN_DIR}"
  find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum
) > "${TMP_MAN}"
mv "${TMP_MAN}" "${MANIFEST}"
sha256sum "${MANIFEST}" > "${MANIFEST}.sha256"

echo "[2/6] Create complete run snapshot: ${OUT}"
tar -C /home/user -czf "${OUT}" \
  "$(basename "${RUN_DIR}")" \
  iDock-Pro-Max-mirror-latest \
  iDock-Pro-Max-mirror-latest.path

SIZE="$(stat -c '%s' "${OUT}")"
echo "Snapshot bytes: ${SIZE}"
if (( SIZE >= 2147483648 )); then
  PARTS_DIR="${OUT}.parts"
  mkdir -p "${PARTS_DIR}"
  echo "[3/6] Snapshot is >=2GiB; splitting into 500MiB parts"
  split -b 500M -d -a 3 "${OUT}" "${PARTS_DIR}/part-"
  (
    cd "${PARTS_DIR}"
    sha256sum part-* > SHA256SUMS.txt
  )
  UPLOAD_FILES=()
  while IFS= read -r -d '' f; do UPLOAD_FILES+=("${f}"); done < <(find "${PARTS_DIR}" -maxdepth 1 -type f -print0 | sort -z)
else
  echo "[3/6] Snapshot below 2GiB; upload single file"
  sha256sum "${OUT}" > "${OUT}.sha256"
  UPLOAD_FILES=("${OUT}" "${OUT}.sha256")
fi

echo "[4/6] Upload manifest and checksum files"
gh release upload "${TAG}" --repo "${REPO}" --clobber \
  "${MANIFEST}" "${MANIFEST}.sha256"

echo "[5/6] Upload snapshot assets"
gh release upload "${TAG}" --repo "${REPO}" --clobber "${UPLOAD_FILES[@]}"

echo "[6/6] Copy key manifests to chat report directory"
mkdir -p "${CHAT_REPORT}"
cp -a "${MANIFEST}" "${MANIFEST}.sha256" "${CHAT_REPORT}/"
if (( SIZE < 2147483648 )); then
  cp -a "${OUT}.sha256" "${CHAT_REPORT}/"
fi

gh api "repos/${REPO}/releases/tags/${TAG}?per_page=100" \
  --jq '"release_assets=\(.assets|length)"'

echo "DONE ${OUT}"
