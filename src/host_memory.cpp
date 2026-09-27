#include "host_memory.hpp"
#include <fstream>
#include <filesystem>
namespace sf {
std::string file_sha256(const std::wstring& path) {
    BCRYPT_ALG_HANDLE algorithm=nullptr;BCRYPT_HASH_HANDLE hash=nullptr;
    std::vector<unsigned char> object; // must outlive hash even on exception
    require(BCryptOpenAlgorithmProvider(&algorithm,BCRYPT_SHA256_ALGORITHM,nullptr,0)>=0,"SHA256 provider");
    try {
        DWORD object_size=0,got=0;
        require(BCryptGetProperty(algorithm,BCRYPT_OBJECT_LENGTH,reinterpret_cast<PUCHAR>(&object_size),4,&got,0)>=0,"SHA256 object");
        object.resize(object_size);
        require(BCryptCreateHash(algorithm,&hash,object.data(),object_size,nullptr,0,0)>=0,"SHA256 create");
        std::ifstream file(std::filesystem::path(path),std::ios::binary);require(file.is_open(),"EXE open");
        std::vector<unsigned char> bytes(1<<20);unsigned char digest[32]{};
        while(file) {file.read(reinterpret_cast<char*>(bytes.data()),bytes.size());auto n=file.gcount();
            if(n)require(BCryptHashData(hash,bytes.data(),static_cast<ULONG>(n),0)>=0,"SHA256 update");}
        require(file.eof(),"EXE read");
        require(BCryptFinishHash(hash,digest,sizeof digest,0)>=0,"SHA256 finish");
        BCryptDestroyHash(hash);hash=nullptr;BCryptCloseAlgorithmProvider(algorithm,0);algorithm=nullptr;
        std::string out;const char* hex="0123456789abcdef";
        for(auto byte:digest){out+=hex[byte>>4];out+=hex[byte&15];}return out;
    }catch(...) {if(hash)BCryptDestroyHash(hash);if(algorithm)BCryptCloseAlgorithmProvider(algorithm,0);throw;}
}
}
