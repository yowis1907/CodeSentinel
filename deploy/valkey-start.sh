#!/bin/sh
set -eu
umask 077

password_hash() {
    case "$1" in
        ''|*[!a-zA-Z0-9]*) exit 1 ;;
    esac
    if [ "$CS_ENVIRONMENT" = production ]; then
        case "$1" in
            csDev*) exit 1 ;;
        esac
        [ "${#1}" -ge 32 ] || exit 1
    fi
    printf '%s' "$1" | sha256sum | cut -d ' ' -f 1
}

api_hash=$(password_hash "$CS_VALKEY_API_PASSWORD")
worker_hash=$(password_hash "$CS_VALKEY_WORKER_PASSWORD")
launcher_hash=$(password_hash "$CS_VALKEY_LAUNCHER_PASSWORD")
beat_hash=$(password_hash "$CS_VALKEY_BEAT_PASSWORD")
[ "$api_hash" != "$worker_hash" ] && [ "$api_hash" != "$launcher_hash" ] &&
    [ "$worker_hash" != "$launcher_hash" ] && [ "$beat_hash" != "$launcher_hash" ] &&
    [ "$beat_hash" != "$api_hash" ] && [ "$beat_hash" != "$worker_hash" ] || exit 1

cat > /tmp/users.acl <<EOF
user default off
user api on #$api_hash +ping +select +client|setinfo +client|setname +multi +exec +discard (+incrby +expire +ttl ~rl:*) (+lpush ~celery)
user worker on #$worker_hash ~* &* +@all -@admin -acl -config -shutdown +client|setinfo +client|setname
user launcher on #$launcher_hash (+brpop ~launch) (+lpush ~finalize)
user beat on #$beat_hash +ping +select +client|setinfo +client|setname (+lpush ~celery)
EOF
unset CS_VALKEY_API_PASSWORD CS_VALKEY_WORKER_PASSWORD CS_VALKEY_LAUNCHER_PASSWORD CS_VALKEY_BEAT_PASSWORD
exec valkey-server --save "" --appendonly no --aclfile /tmp/users.acl
