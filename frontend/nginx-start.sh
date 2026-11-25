#!/bin/sh
set -euf

hsts=''
if [ "${CS_ENVIRONMENT:-development}" = production ]; then
    hsts='max-age=63072000; includeSubDomains'
fi
printf 'map $host $codesentinel_hsts { default "%s"; }\n' "$hsts" > /tmp/codesentinel-hsts.conf

# Trust X-Forwarded-For only from the TLS proxy in front of this container, so
# the API rate limits see the real client address instead of the proxy's.
realip=/tmp/codesentinel-realip.conf
: > "$realip"
if [ -n "${CS_TRUSTED_PROXY_CIDRS:-}" ]; then
    for cidr in $(printf '%s' "$CS_TRUSTED_PROXY_CIDRS" | tr ',' ' '); do
        case "$cidr" in
            *[!0-9A-Fa-f:./]* | '' | 0.0.0.0/0 | ::/0)
                echo "CS_TRUSTED_PROXY_CIDRS: rejected entry '$cidr'" >&2
                exit 1
                ;;
        esac
        printf 'set_real_ip_from %s;\n' "$cidr" >> "$realip"
    done
    printf 'real_ip_header X-Forwarded-For;\nreal_ip_recursive on;\n' >> "$realip"
fi

exec nginx -g 'daemon off;'
