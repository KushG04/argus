#!/bin/sh
# One-time, per-Mac setup. Only the public certificate fingerprint is saved here.
set -eu
cd "$(dirname "$0")"
umask 077
name='Argus Local Development'
keychain="$HOME/Library/Keychains/login.keychain-db"
pin=../.tools/argus-signing.sha1
if [ -e "$pin" ] || /usr/bin/security find-certificate -c "$name" "$keychain" >/dev/null 2>&1; then
    echo "An Argus identity or pin already exists. Refusing to replace it." >&2
    exit 1
fi
mkdir -p ../.tools
# Use a private temporary directory outside the checkout, even on failure.
work=$(mktemp -d "${TMPDIR:-/private/tmp}/argus-sign.XXXXXXXX")
trap 'rm -f "$work"/config "$work"/identity.p12 "$work"/cert.pem "$work"/key.pem; rmdir "$work"' EXIT
cat > "$work/config" <<END
[req]
prompt = no
distinguished_name = subject
x509_extensions = signing
[subject]
CN = $name
[signing]
basicConstraints = critical,CA:FALSE
keyUsage = critical,digitalSignature
extendedKeyUsage = critical,codeSigning
subjectKeyIdentifier = hash
END
/usr/bin/openssl req -new -newkey rsa:3072 -nodes -x509 -sha256 -days 3650 \
    -config "$work/config" -keyout "$work/key.pem" -out "$work/cert.pem"
fingerprint=$(/usr/bin/openssl x509 -in "$work/cert.pem" -noout -fingerprint -sha1 | cut -d= -f2 | tr -d :)
[ "${#fingerprint}" -eq 40 ]
# The temporary export is protected by directory and file permissions. Import
# the key as non-extractable, with unattended use limited to Apple's codesign.
passphrase=$(/usr/bin/openssl rand -hex 24)
printf '%s\n' "$passphrase" | /usr/bin/openssl pkcs12 -export -descert -name "$name" -inkey "$work/key.pem" -in "$work/cert.pem" \
    -out "$work/identity.p12" -passout stdin
/usr/bin/security import "$work/identity.p12" -k "$keychain" -f pkcs12 -P "$passphrase" -x -T /usr/bin/codesign
unset passphrase
printf '%s\n' "$fingerprint" > "$pin"
/usr/bin/security find-identity -p codesigning "$keychain" | grep -F "$fingerprint"
