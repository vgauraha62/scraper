Based on the situation described in your text—where the environment variables load correctly, but the connection to httpbin.org times out or fails with DNS errors—the issue is almost certainly Docker Network Isolation.

Your proxy (192.168.1.50) is likely running on your local machine (Host) or your Local Area Network (LAN). By default, Docker containers run inside their own private network (Bridge mode) and cannot easily access the Host's LAN IP addresses.

Here is the solution, ordered from easiest to most robust.

Solution 1: Use "Host" Networking (Quickest Fix)
By running the container with --network host, the container shares the network stack with your Ubuntu machine. It effectively removes the network barrier.

Run this command:

bash

docker run --rm \
 --network host \
 --env-file .env \
 -p 8000:8000 \
 scraper-api-v2
Why this works: The container now acts exactly like a process running directly on your Ubuntu machine. It can see 192.168.1.50 just like your browser can.
Note: You don't strictly need -p 8000:8000 with --network host because the ports are already mapped directly, but keeping it doesn't hurt.
