"""Redis Streams job queue, expiring payloads, idempotent submit, and reclaimable work."""
import hashlib
import json
import os
import time
import uuid

STREAM = "discovery:jobs"
GROUP = "ranking-workers"
TTL = 900
CAPACITY = 256

SUBMIT = """
local previous = redis.call('GET', KEYS[1])
if previous then
  local sep = string.find(previous, ':')
  local id = string.sub(previous, 1, sep-1)
  local digest = string.sub(previous, sep+1)
  if digest ~= ARGV[2] then return {'conflict', id} end
  if redis.call('EXISTS','discovery:job:' .. id) == 1 then return {'existing', id} end
end
if redis.call('XLEN', KEYS[3]) >= tonumber(ARGV[6]) then return {'full',''} end
redis.call('HSET',KEYS[2],'owner',ARGV[3],'request',ARGV[4],'status','queued','attempts',0)
redis.call('EXPIRE',KEYS[2],ARGV[5])
redis.call('SET',KEYS[1],ARGV[1] .. ':' .. ARGV[2],'EX',ARGV[5])
redis.call('XADD',KEYS[3],'*','job_id',ARGV[1])
return {'created',ARGV[1]}
"""
START = """
if redis.call('EXISTS',KEYS[1]) == 0 then return {0,''} end
local status=redis.call('HGET',KEYS[1],'status')
if status=='done' or status=='failed' then return {0,''} end
local attempts=redis.call('HINCRBY',KEYS[1],'attempts',1)
redis.call('HSET',KEYS[1],'status','running','lease',ARGV[1])
return {attempts,redis.call('HGET',KEYS[1],'request')}
"""
FINISH = """
if redis.call('HGET',KEYS[1],'lease') ~= ARGV[1] then return 0 end
redis.call('HSET',KEYS[1],'status',ARGV[2],'result',ARGV[3])
redis.call('HDEL',KEYS[1],'request','lease')
redis.call('HINCRBY',KEYS[2],ARGV[2],1)
return 1
"""
LIMIT = """
local n = redis.call('INCR',KEYS[1])
if n == 1 then redis.call('EXPIRE',KEYS[1],ARGV[1]) end
return n
"""


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def job_key(job_id):
    return "discovery:job:" + job_id


class QueueConflict(Exception):
    pass


class QueueFull(Exception):
    pass


class RedisJobs:
    def __init__(self, redis, ttl=TTL, capacity=CAPACITY):
        self.redis, self.ttl, self.capacity = redis, ttl, capacity

    @classmethod
    def from_url(cls, url):
        import redis
        return cls(redis.Redis.from_url(url,decode_responses=True,socket_connect_timeout=3,socket_timeout=8))

    def ensure_group(self):
        try:
            self.redis.xgroup_create(STREAM,GROUP,id="0",mkstream=True)
        except Exception as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    def submit(self, owner, key, request):
        payload = json.dumps(request,sort_keys=True,separators=(",",":"),ensure_ascii=False)
        job_id = str(uuid.uuid4())
        outcome, actual = self.redis.eval(SUBMIT,3,
            "discovery:idem:"+digest(owner+":"+key),job_key(job_id),STREAM,
            job_id,digest(payload),owner,payload,self.ttl,self.capacity)
        if outcome == "conflict":
            raise QueueConflict
        if outcome == "full":
            raise QueueFull
        return actual,outcome == "created"

    def get(self, owner, job_id):
        state = self.redis.hgetall(job_key(job_id))
        if not state or state.get("owner") != owner:
            return None
        result = {"id":job_id,"status":state["status"]}
        if state.get("result"):
            result["result"] = json.loads(state["result"])
        return result

    def rate_allowed(self, owner, limit, window=60):
        return self.redis.eval(LIMIT,1,"discovery:quota:"+digest(owner),window) <= limit

    def next(self, consumer, idle_ms=120000, block_ms=2000):
        # A crashed worker's pending record can be reclaimed. Stream contains ID only.
        claimed = self.redis.xautoclaim(STREAM,GROUP,consumer,idle_ms,"0-0",count=1)
        if claimed[1]:
            return claimed[1][0]
        batch = self.redis.xreadgroup(GROUP,consumer,{STREAM:">"},count=1,block=block_ms)
        return batch[0][1][0] if batch else None

    def handle(self, entry, fields, retrieve):
        job_id = fields["job_id"]
        lease = str(uuid.uuid4())
        attempts,payload = self.redis.eval(START,1,job_key(job_id),lease)
        if not attempts:
            self._ack(entry)
            return
        try:
            if attempts > 3:
                raise RuntimeError("attempts exhausted")
            request = json.loads(payload)
            result = retrieve(request["jobs"],request["profile"],request["limit"])
            status = "done"
        except Exception:
            # Keep pending for reclaim on transient errors. No request content in logs.
            if attempts < 3:
                return
            status,result = "failed",{"message":"Ranking unavailable after retries"}
        if self.redis.eval(FINISH,2,job_key(job_id),"discovery:worker:counts",lease,status,json.dumps(result)):
            self._ack(entry)
        elif not self.redis.exists(job_key(job_id)):
            self._ack(entry)

    def _ack(self, entry):
        # Acknowledgment and deletion run together to keep the stream bounded.
        with self.redis.pipeline(transaction=True) as pipe:
            pipe.xack(STREAM,GROUP,entry).xdel(STREAM,entry).execute()

    def metrics(self):
        counts = self.redis.hgetall("discovery:worker:counts")
        return {"queued":self.redis.xlen(STREAM),"done":int(counts.get("done",0)),
                "failed":int(counts.get("failed",0))}
