// Process-local Vulkan measurement layer for the single-instance, single-device benchmark.
#define VK_NO_PROTOTYPES
#define vkNegotiateLoaderLayerInterfaceVersion vkCounterHeaderOnlyNegotiation
#include <vulkan/vk_layer.h>
#undef vkNegotiateLoaderLayerInterfaceVersion
#include <atomic>
#include <cstring>
#ifdef _WIN32
#define EX extern "C" __declspec(dllexport)
#else
#define EX extern "C" __attribute__((visibility("default")))
#endif
static PFN_vkGetInstanceProcAddr nextInstance;
static PFN_vkGetDeviceProcAddr nextDevice;
static VkInstance instance;
static PFN_vkCmdDraw draw;
static PFN_vkCmdDrawIndexed indexed;
static PFN_vkCmdDrawIndirect indirect;
static PFN_vkCmdDrawIndexedIndirect indirectIndexed;
static PFN_vkCmdDrawIndirectCount indirectCount;
static PFN_vkCmdDrawIndexedIndirectCount indirectIndexedCount;
static std::atomic<uint64_t> count{};
EX uint64_t campusDrawCount(){return count.load(std::memory_order_relaxed);}
static VKAPI_ATTR void VKAPI_CALL drawCall(VkCommandBuffer c,uint32_t v,uint32_t n,uint32_t f,uint32_t b){++count;draw(c,v,n,f,b);}
static VKAPI_ATTR void VKAPI_CALL indexedCall(VkCommandBuffer c,uint32_t v,uint32_t n,uint32_t f,int32_t o,uint32_t b){++count;indexed(c,v,n,f,o,b);}
static VKAPI_ATTR void VKAPI_CALL indirectCall(VkCommandBuffer c,VkBuffer b,VkDeviceSize o,uint32_t n,uint32_t s){++count;indirect(c,b,o,n,s);}
static VKAPI_ATTR void VKAPI_CALL indirectIndexedCall(VkCommandBuffer c,VkBuffer b,VkDeviceSize o,uint32_t n,uint32_t s){++count;indirectIndexed(c,b,o,n,s);}
static VKAPI_ATTR void VKAPI_CALL indirectCountCall(VkCommandBuffer c,VkBuffer b,VkDeviceSize o,VkBuffer d,VkDeviceSize f,uint32_t n,uint32_t s){++count;indirectCount(c,b,o,d,f,n,s);}
static VKAPI_ATTR void VKAPI_CALL indirectIndexedCountCall(VkCommandBuffer c,VkBuffer b,VkDeviceSize o,VkBuffer d,VkDeviceSize f,uint32_t n,uint32_t s){++count;indirectIndexedCount(c,b,o,d,f,n,s);}
template<class T> static T* chain(const void* p,VkStructureType type){
    while(p){auto e=reinterpret_cast<const T*>(p);if(e->sType==type&&e->function==VK_LAYER_LINK_INFO)return const_cast<T*>(e);p=e->pNext;}
    return nullptr;
}
static VKAPI_ATTR VkResult VKAPI_CALL createInstance(const VkInstanceCreateInfo* info,const VkAllocationCallbacks* a,VkInstance* i){
    auto c=chain<VkLayerInstanceCreateInfo>(info->pNext,VK_STRUCTURE_TYPE_LOADER_INSTANCE_CREATE_INFO);if(!c)return VK_ERROR_INITIALIZATION_FAILED;
    nextInstance=c->u.pLayerInfo->pfnNextGetInstanceProcAddr;c->u.pLayerInfo=c->u.pLayerInfo->pNext;
    auto r=((PFN_vkCreateInstance)nextInstance(nullptr,"vkCreateInstance"))(info,a,i);if(r==VK_SUCCESS)instance=*i;return r;
}
static VKAPI_ATTR VkResult VKAPI_CALL createDevice(VkPhysicalDevice p,const VkDeviceCreateInfo* info,const VkAllocationCallbacks* a,VkDevice* d){
    auto c=chain<VkLayerDeviceCreateInfo>(info->pNext,VK_STRUCTURE_TYPE_LOADER_DEVICE_CREATE_INFO);if(!c)return VK_ERROR_INITIALIZATION_FAILED;
    auto gi=c->u.pLayerInfo->pfnNextGetInstanceProcAddr;nextDevice=c->u.pLayerInfo->pfnNextGetDeviceProcAddr;c->u.pLayerInfo=c->u.pLayerInfo->pNext;
    auto r=((PFN_vkCreateDevice)gi(instance,"vkCreateDevice"))(p,info,a,d);if(r!=VK_SUCCESS)return r;
#define GET(n,name) n=(PFN_##name)nextDevice(*d,#name);
    GET(draw,vkCmdDraw) GET(indexed,vkCmdDrawIndexed) GET(indirect,vkCmdDrawIndirect) GET(indirectIndexed,vkCmdDrawIndexedIndirect)
    GET(indirectCount,vkCmdDrawIndirectCount) GET(indirectIndexedCount,vkCmdDrawIndexedIndirectCount)
    return r;
}
static PFN_vkVoidFunction intercept(const char* n){
#define IF(name,fn) if(!std::strcmp(n,name))return reinterpret_cast<PFN_vkVoidFunction>(fn);
    IF("vkCreateInstance",createInstance) IF("vkCreateDevice",createDevice)
    IF("vkCmdDraw",drawCall) IF("vkCmdDrawIndexed",indexedCall)
    IF("vkCmdDrawIndirect",indirectCall) IF("vkCmdDrawIndexedIndirect",indirectIndexedCall)
    IF("vkCmdDrawIndirectCount",indirectCountCall) IF("vkCmdDrawIndexedIndirectCount",indirectIndexedCountCall)
    return nullptr;
}
EX VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL vkGetDeviceProcAddr(VkDevice d,const char* n){IF("vkGetDeviceProcAddr",vkGetDeviceProcAddr)auto f=intercept(n);return f?f:nextDevice(d,n);}
EX VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL vkGetInstanceProcAddr(VkInstance i,const char* n){IF("vkGetInstanceProcAddr",vkGetInstanceProcAddr)IF("vkGetDeviceProcAddr",vkGetDeviceProcAddr)auto f=intercept(n);return f?f:nextInstance?nextInstance(i,n):nullptr;}
EX VKAPI_ATTR VkResult VKAPI_CALL vkNegotiateLoaderLayerInterfaceVersion(VkNegotiateLayerInterface* i){
    if(!i||i->loaderLayerInterfaceVersion<2)return VK_ERROR_INITIALIZATION_FAILED;i->loaderLayerInterfaceVersion=2;i->pfnGetInstanceProcAddr=vkGetInstanceProcAddr;i->pfnGetDeviceProcAddr=vkGetDeviceProcAddr;i->pfnGetPhysicalDeviceProcAddr=nullptr;return VK_SUCCESS;
}
