#pragma once
#include <string>
namespace sf {
inline std::string json_string(const std::string& s){
 std::string out="\"";const char* hex="0123456789abcdef";
 for(unsigned char c:s){
  if(c=='"' || c=='\\'){out+='\\';out+=static_cast<char>(c);}
  else if(c<32){out+="\\u00";out+=hex[c>>4];out+=hex[c&15];}
  else out+=static_cast<char>(c);
 }
 return out+'"';
}
}
