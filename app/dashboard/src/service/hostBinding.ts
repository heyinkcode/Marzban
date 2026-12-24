import type { NodeType } from "contexts/NodesContext";

type Host = { address: string; node_id?: number | null };

// A draft copy must never inherit a hidden binding. Zero is UI-only and fails validation.
export const copyHost = <T extends Host>(source: T) => ({
  ...source,
  node_id: source.node_id == null ? null : 0,
});

const addressKey = (value: string) =>
  value.trim().replace(/\.+$/, "").replace(/^\[|\]$/g, "").toLowerCase();

export function bindingIssue(host: Host, nodes: NodeType[]) {
  if (host.node_id === 0) return "hostsDialog.chooseBinding";
  if (host.node_id != null && !nodes.some(node => node.id === host.node_id))
    return "hostsDialog.missingBinding";
  const addresses = host.address.split(",").map(addressKey);
  if (nodes.some(node => node.access_mode === "restricted" &&
      node.id !== host.node_id && addresses.includes(addressKey(node.address))))
    return "hostsDialog.conflict";
  return null;
}
