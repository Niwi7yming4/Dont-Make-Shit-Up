"""Toy deterministic algorithm; not Spiral or a generic provenance proof."""
import hashlib
import json

def digest(x):
    return hashlib.sha256(json.dumps(x, separators=(',', ':')).encode()).hexdigest()

def layout(graph):
    return list(reversed(graph))

def check(graph, result, parent):
    return digest(graph) == parent and layout(graph) == result

if __name__ == '__main__':
    a, b = [1,2,3], [3,2,1]
    good = layout(a)
    wrong = layout(b)
    assert sum(good) == sum(wrong)
    assert check(a, good, digest(a))
    assert not check(a, wrong, digest(a))
    print(json.dumps({'same_score': True, 'correct_chain': check(a,good,digest(a)), 'mixed_chain': check(a,wrong,digest(a))}))
