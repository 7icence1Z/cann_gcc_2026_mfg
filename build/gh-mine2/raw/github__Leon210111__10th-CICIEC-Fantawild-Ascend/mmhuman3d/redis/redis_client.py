import redis

class RedisClient:
    def __init__(self, host: str, port: int):
        self.host = host
        self.port = port
        self.redis = None
    
    def start(self):
        self.redis = redis.Redis(
            host=self.host,
            port=self.port,
            decode_responses=True)
        print(f"Connection to Redis DataBase {self.host}:{self.port}\n")
    
    def close(self):
        self.redis.close()
        print("Redis Connection Closed.\n")
    
    def store(self, queue: str, data: str):
        self.redis.rpush(queue, data)

    def fetch(self, queue: str) -> str:
        data = self.redis.lpop(queue)
        return data