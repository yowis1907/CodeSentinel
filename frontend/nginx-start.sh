#!/bin/sh
set -eu

hsts=''
if [ "${CS_ENVIRONMENT:-development}" = production ]; then
    hsts='max-age=63072000; includeSubDomains'
fi
printf 'map $host $codesentinel_hsts { default "%s"; }\n' "$hsts" > /tmp/codesentinel-hsts.conf
exec nginx -g 'daemon off;'
