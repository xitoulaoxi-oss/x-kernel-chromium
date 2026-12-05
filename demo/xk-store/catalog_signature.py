"""Ed25519 signature verification for storefront catalogs."""

import ctypes as C


class StoreError(ValueError):
    pass


def verify_ed25519(public_key, message, signature):
    try:
        lib = C.CDLL("libcrypto.so.3")
    except OSError:
        lib = C.CDLL("libcrypto.so.1.1")
    ptr, n, i, data = C.c_void_p, C.c_size_t, C.c_int, C.c_char_p

    def bind(name, result, *args):
        fn = getattr(lib, name)
        fn.restype, fn.argtypes = result, args
        return fn

    bio_new = bind("BIO_new_mem_buf", ptr, data, i)
    bio_free = bind("BIO_free", i, ptr)
    read_key = bind("PEM_read_bio_PUBKEY", ptr, ptr, ptr, ptr, ptr)
    if hasattr(lib, "EVP_PKEY_is_a"):
        key_is_a = bind("EVP_PKEY_is_a", i, ptr, data)
    else:
        key_id = bind("EVP_PKEY_id", i, ptr)
        algorithm_id = bind("OBJ_txt2nid", i, data)
        def key_is_a(key, algorithm):
            return int(key_id(key) == algorithm_id(algorithm))
    free_key = bind("EVP_PKEY_free", None, ptr)
    new_context = bind("EVP_MD_CTX_new", ptr)
    free_context = bind("EVP_MD_CTX_free", None, ptr)
    verify_init = bind("EVP_DigestVerifyInit", i, ptr, ptr, ptr, ptr, ptr)
    verify = bind("EVP_DigestVerify", i, ptr, data, n, data, n)
    bio = bio_new(public_key, len(public_key))
    key = read_key(bio, None, None, None) if bio else None
    ctx = new_context()
    try:
        if not (key and ctx and key_is_a(key, b"ED25519") == 1
                and verify_init(ctx, None, None, None, key) == 1
                and verify(ctx, signature, len(signature), message, len(message)) == 1):
            raise StoreError("商店目录签名验证失败")
    finally:
        free_context(ctx)
        free_key(key)
        bio_free(bio)
