import time
import redis
from redis_client import RedisClient
from tcp_server import TCPServer
import json

REDIS_HOST = "127.0.0.1"
REDIS_PORT = 6379
REDIS_QUEUE_NAME = "SPIN_TCP:BoneAxis"

packet = {
    "bone_axis": [
        [0,0,0],
        [1,0,0],
        [0,0,0],
        [0,0,0],
        [0,0,0],
        [0,0,0],
        [0,0,0],
        [0,0,0],
        [0,0,0],
        [0,0,0],
        [0,0,0],
        [0,0,0],
        [0,0,0],
        [0,0,0],
        [0,0,0],
        [0,0,0],
        [0,0,0],
        [0,0,0],
        [0,0,0],
        [0,0,0],
        [0,0,0],
        [0,0,0],
        [0,0,0],
        [0,0,0]
    ]
}

def main():
    redis_client = RedisClient(REDIS_HOST, REDIS_PORT)
    cnt = 0

    try:
        redis_client.start()

        while cnt < 100:
            packet_json = json.dumps(packet)
            redis_client.store(REDIS_QUEUE_NAME, packet_json)
            print(f"Packet {cnt} Send\n")
            cnt += 1
            time.sleep(0.2)


    except redis.RedisError as e:
        print(f"Redis连接/操作异常: {e}")
    except KeyboardInterrupt:
        print("\n接收到停止指令，正在关闭连接...")
    finally:
        redis_client.close()
        print("Redis和TCP连接已全部关闭")

if __name__ =='__main__':
    main()
