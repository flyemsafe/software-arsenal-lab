#!/usr/bin/env python3
"""Print, as PEM, the root CA that this machine's trust store uses to verify a host's certificate.

The edge lab's Routes serve the cluster ingress certificate, while the playbooks pin each server VM's own CA;
appending this root to those pinned files lets one file verify both.

  edge/tools/ingress-root-ca.py <host>
"""
import socket
import ssl
import sys

host = sys.argv[1]
ctx = ssl.create_default_context()
with socket.create_connection((host, 443), timeout=20) as s, ctx.wrap_socket(s, server_hostname=host) as t:
    print(ssl.DER_cert_to_PEM_cert(t.get_verified_chain()[-1]), end="")
