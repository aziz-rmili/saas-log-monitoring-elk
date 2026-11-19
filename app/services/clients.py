"""Connexions aux services (créées à la première utilisation, une par processus)."""
from functools import lru_cache

from elasticsearch import Elasticsearch
from pymongo import MongoClient
from redis import Redis

import config


@lru_cache(maxsize=1)
def get_es() -> Elasticsearch:
    return Elasticsearch(config.ES_HOST, request_timeout=30)


@lru_cache(maxsize=1)
def get_mongo():
    """Retourne la base MongoDB de l'application."""
    return MongoClient(config.MONGO_URI, serverSelectionTimeoutMS=3000)[config.MONGO_DB]


@lru_cache(maxsize=1)
def get_redis() -> Redis:
    return Redis(host=config.REDIS_HOST, port=config.REDIS_PORT, decode_responses=True,
                 socket_timeout=2, socket_connect_timeout=2)
