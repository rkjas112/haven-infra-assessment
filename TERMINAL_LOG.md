# Terminal log — B0

## Before

Captured right after `kubectl apply -f k8s/` with the original, unmodified manifests (~60s after apply).

```console
$ kubectl -n haven describe pod -l app=photo-api
Name:             photo-api-d999f6fc7-22xj2
Namespace:        haven
Priority:         0
Service Account:  photo-api
Node:             haven-control-plane/172.18.0.2
Start Time:       Sun, 06 Dec 2026 18:41:47 +0530
Labels:           app=photo-api
                  pod-template-hash=d999f6fc7
Annotations:      <none>
Status:           Running
IP:               10.244.0.2
IPs:
  IP:           10.244.0.2
Controlled By:  ReplicaSet/photo-api-d999f6fc7
Containers:
  photo-api:
    Container ID:   containerd://493b317938fcafb7b3a14b78fc04129b31f77696ff68e2647eb973b8566b6255
    Image:          haven/photo-api:dev
    Image ID:       docker.io/library/import-2026-12-06@sha256:2c3dd0bac5a2530d78a32d600e7d6610fbe001be77ed1b294650d388aac79e34
    Port:           8080/TCP
    Host Port:      0/TCP
    State:          Running
      Started:      Sun, 06 Dec 2026 18:42:38 +0530
    Last State:     Terminated
      Reason:       Error
      Exit Code:    137
      Started:      Sun, 06 Dec 2026 18:41:48 +0530
      Finished:     Sun, 06 Dec 2026 18:42:37 +0530
    Ready:          False
    Restart Count:  1
    Liveness:       http-get http://:8080/health delay=5s timeout=1s period=5s #success=1 #failure=3
    Readiness:      http-get http://:8080/health delay=0s timeout=1s period=5s #success=1 #failure=3
    Environment:    <none>
    Mounts:
      /var/run/secrets/kubernetes.io/serviceaccount from kube-api-access-s2c82 (ro)
Conditions:
  Type                        Status
  PodReadyToStartContainers   True 
  Initialized                 True 
  Ready                       False 
  ContainersReady             False 
  PodScheduled                True 
Volumes:
  kube-api-access-s2c82:
    Type:                    Projected (a volume that contains injected data from multiple sources)
    TokenExpirationSeconds:  3607
    ConfigMapName:           kube-root-ca.crt
    Optional:                false
    DownwardAPI:             true
QoS Class:                   BestEffort
Node-Selectors:              <none>
Tolerations:                 node.kubernetes.io/not-ready:NoExecute op=Exists for 300s
                             node.kubernetes.io/unreachable:NoExecute op=Exists for 300s
Events:
  Type     Reason            Age                From               Message
  ----     ------            ----               ----               -------
  Warning  FailedScheduling  67s                default-scheduler  0/1 nodes are available: 1 node(s) had untolerated taint(s). no new claims to deallocate, preemption: 0/1 nodes are available: 1 Preemption is not helpful for scheduling.
  Normal   Scheduled         56s                default-scheduler  Successfully assigned haven/photo-api-d999f6fc7-22xj2 to haven-control-plane
  Warning  Unhealthy         36s (x3 over 46s)  kubelet            spec.containers{photo-api}: Liveness probe failed: HTTP probe failed with statuscode: 404
  Normal   Killing           36s                kubelet            spec.containers{photo-api}: Container photo-api failed liveness probe, will be restarted
  Normal   Pulled            6s (x2 over 55s)   kubelet            spec.containers{photo-api}: Container image "haven/photo-api:dev" already present on machine and can be accessed by the pod
  Normal   Created           6s (x2 over 55s)   kubelet            spec.containers{photo-api}: Container created
  Normal   Started           5s (x2 over 55s)   kubelet            spec.containers{photo-api}: Container started
  Warning  Unhealthy         5s (x3 over 55s)   kubelet            spec.containers{photo-api}: Readiness probe failed: Get "http://10.244.0.2:8080/health": dial tcp 10.244.0.2:8080: connect: connection refused
  Warning  Unhealthy         0s (x12 over 55s)  kubelet            spec.containers{photo-api}: Readiness probe failed: HTTP probe failed with statuscode: 404
```

## After

Captured after all fixes in `k8s/` were applied and `scripts/verify_b0.sh` passed (`B0 OK (restarts: 0)`).

```console
$ kubectl -n haven get pods
NAME                         READY   STATUS    RESTARTS   AGE
photo-api-64f95fc788-cmrnp   1/1     Running   0          40s

$ kubectl -n haven describe pod -l app=photo-api
Name:             photo-api-64f95fc788-cmrnp
Namespace:        haven
Priority:         0
Service Account:  photo-api
Node:             haven-control-plane/172.18.0.2
Start Time:       Sun, 06 Dec 2026 18:47:32 +0530
Labels:           app=photo-api
                  pod-template-hash=64f95fc788
Annotations:      <none>
Status:           Running
IP:               10.244.0.7
IPs:
  IP:           10.244.0.7
Controlled By:  ReplicaSet/photo-api-64f95fc788
Containers:
  photo-api:
    Container ID:   containerd://658009f7f5b2d6fc1228e7be83854595778af0bb070536ae8ea61946101e94f4
    Image:          haven/photo-api:dev
    Image ID:       docker.io/library/import-2026-12-06@sha256:2c3dd0bac5a2530d78a32d600e7d6610fbe001be77ed1b294650d388aac79e34
    Port:           8080/TCP (http)
    Host Port:      0/TCP (http)
    State:          Running
      Started:      Sun, 06 Dec 2026 18:47:33 +0530
    Ready:          True
    Restart Count:  0
    Liveness:       http-get http://:8080/healthz delay=5s timeout=1s period=5s #success=1 #failure=3
    Readiness:      http-get http://:8080/ready delay=0s timeout=1s period=5s #success=1 #failure=3
    Environment:    <none>
    Mounts:
      /var/run/secrets/kubernetes.io/serviceaccount from kube-api-access-94dhx (ro)
Conditions:
  Type                        Status
  PodReadyToStartContainers   True 
  Initialized                 True 
  Ready                       True 
  ContainersReady             True 
  PodScheduled                True 
Volumes:
  kube-api-access-94dhx:
    Type:                    Projected (a volume that contains injected data from multiple sources)
    TokenExpirationSeconds:  3607
    ConfigMapName:           kube-root-ca.crt
    Optional:                false
    DownwardAPI:             true
QoS Class:                   BestEffort
Node-Selectors:              <none>
Tolerations:                 node.kubernetes.io/not-ready:NoExecute op=Exists for 300s
                             node.kubernetes.io/unreachable:NoExecute op=Exists for 300s
Events:
  Type     Reason     Age   From               Message
  ----     ------     ----  ----               -------
  Normal   Scheduled  40s   default-scheduler  Successfully assigned haven/photo-api-64f95fc788-cmrnp to haven-control-plane
  Normal   Pulled     39s   kubelet            spec.containers{photo-api}: Container image "haven/photo-api:dev" already present on machine and can be accessed by the pod
  Normal   Created    39s   kubelet            spec.containers{photo-api}: Container created
  Normal   Started    39s   kubelet            spec.containers{photo-api}: Container started
  Warning  Unhealthy  39s   kubelet            spec.containers{photo-api}: Readiness probe failed: Get "http://10.244.0.7:8080/ready": dial tcp 10.244.0.7:8080: connect: connection refused
```
