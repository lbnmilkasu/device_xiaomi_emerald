#include <android/gsi/IGsiService.h>
#include <android/gsi/IImageService.h>
#include <android/gsi/MappedImage.h>
#include <binder/IServiceManager.h>
#include <binder/ProcessState.h>
#include <iostream>
#include <string>
#include <unistd.h>
int main(int argc, char** argv) {
 if (getuid()!=0 || argc!=4) return 2;
 std::string op=argv[1], slot=argv[2], image=argv[3];
 if ((op!="map" && op!="unmap") || slot.empty() || slot.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")!=std::string::npos) return 2;
 if (image!="system_gsi" && image!="system_ext_gsi" && image!="product_gsi" && image!="vendor_gsi") return 2;
 android::ProcessState::self()->startThreadPool();
 auto svc=android::interface_cast<android::gsi::IGsiService>(android::defaultServiceManager()->checkService(android::String16("gsiservice")));
 if(!svc) return 3;
 bool running=true; auto s=svc->isGsiRunning(&running);
 if(!s.isOk() || running) return 4;
 android::sp<android::gsi::IImageService> images;
 s=svc->openImageService("dsu/"+slot+"/", &images);
 if(!s.isOk() || !images) {std::cerr<<s.toString8().c_str(); return 5;}
 if(op=="unmap") s=images->unmapImageDevice(image);
 else {android::gsi::MappedImage m; s=images->mapImageDevice(image,10000,&m); if(s.isOk()) std::cout<<m.path<<std::endl;}
 if(!s.isOk()) {std::cerr<<s.toString8().c_str(); return 6;}
 return 0;
}
