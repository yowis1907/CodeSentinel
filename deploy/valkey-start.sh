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
analyzer_hash=$(password_hash "$CS_VALKEY_ANALYZER_PASSWORD")
[ "$api_hash" != "$worker_hash" ] && [ "$api_hash" != "$analyzer_hash" ] &&
    [ "$worker_hash" != "$analyzer_hash" ] || exit 1

cat > /tmp/users.acl <<EOF
user default off
user api on #$api_hash +ping +select +client|setinfo +client|setname +multi +exec +discard (+incrby +expire +ttl ~rl:*) (+lpush ~celery)
user worker on #$worker_hash ~* &* +@all -@admin -acl -config -shutdown +client|setinfo +client|setname
user analyzer on #$analyzer_hash +ping +select +client|setinfo +client|setname (+brpop ~analyzer) (+lpush ~finalize)
EOF
unset CS_VALKEY_API_PASSWORD CS_VALKEY_WORKER_PASSWORD CS_VALKEY_ANALYZER_PASSWORD
exec valkey-server --save "" --appendonly no --aclfile /tmp/users.acl
