export interface IpamResult {
  target_ip: string; subnet_mask: string; vlan_id: number;
  skipped: string[]; router_checked: boolean; router_error: string | null;
}

/** One line explaining what the allocator checked and skipped. */
export function ipamNote(r: IpamResult): string {
  const parts = [`Free: ${r.target_ip}/${r.subnet_mask}, VLAN ${r.vlan_id}.`];
  if (r.skipped.length) parts.push(`Skipped ${r.skipped.slice(0, 4).join(", ")}${r.skipped.length > 4 ? ` and ${r.skipped.length - 4} more` : ""}.`);
  if (r.router_checked) parts.push("Checked against the router's live config.");
  else if (r.router_error) parts.push("Couldn't read the router's config, so only the database and network were checked.");
  return parts.join(" ");
}
