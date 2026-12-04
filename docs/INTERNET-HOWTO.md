# Internet from a LAN through a router (INET1 - R1 - SW1 - PC)

Values for the usual scheme. Turn on the "Ports" button in the header to see port names on cables.
INET1 (Internet cloud) has 203.0.113.1/24. R1 Gi0/0 = cable to INET1, Gi0/1 = cable to SW1.

1. R1 > "Network and addresses": port Gi0/0 (-> INET1): IP 203.0.113.2, prefix 24. Press Set IP.
2. R1: port Gi0/1 (-> SW1): IP 192.168.50.1, prefix 24.
3. R1 > DHCP: interface Gi0/1, range 192.168.50.100 - 192.168.50.120, Apply. PCs: Renew address.
4. R1 > Routes: network 0.0.0.0, prefix 0, next hop 203.0.113.1. Add route (default route).
5. R1 > NAT: Gi0/1 = inside, Gi0/0 = outside. Rule: ACL 1, port Gi0/0, overload ticked. Add NAT rule.
6. Ping 8.8.8.8 from a PC (Ping mode).

Why: the PC sends to its gateway (R1); R1 needs a route towards the provider (step 4) and must replace the
private source address with its own public one (step 5), otherwise the provider drops the packet.
The Problems panel names the missing step. A "Home router" does steps 1-5 by itself.
CLI equivalent on R1: ip route 0.0.0.0 0.0.0.0 203.0.113.1; interface Gi0/1: ip nat inside;
interface Gi0/0: ip nat outside; access-list 1 permit any; ip nat inside source list 1 interface Gi0/0 overload.
