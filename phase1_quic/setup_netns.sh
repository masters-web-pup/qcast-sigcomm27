#!/usr/bin/env bash
set -euo pipefail

CMD="${1:-init}"

if [[ "$CMD" == "init" ]]; then
  ip netns add ns_srv || true
  ip netns add ns_cli || true
  ip link add veth_srv type veth peer name veth_cli || true
  ip link set veth_srv netns ns_srv
  ip link set veth_cli netns ns_cli
  ip netns exec ns_srv ip addr add 10.0.0.1/24 dev veth_srv
  ip netns exec ns_cli ip addr add 10.0.0.2/24 dev veth_cli
  ip netns exec ns_srv ip link set lo up
  ip netns exec ns_cli ip link set lo up
  ip netns exec ns_srv ip link set veth_srv up
  ip netns exec ns_cli ip link set veth_cli up
elif [[ "$CMD" == "clean" ]]; then
  ip netns del ns_srv 2>/dev/null || true
  ip netns del ns_cli 2>/dev/null || true
fi
