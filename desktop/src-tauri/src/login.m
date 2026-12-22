#import <Foundation/Foundation.h>
#import <ServiceManagement/ServiceManagement.h>

// Return a stable status to Rust, including on Macs predating SMAppService.
int argus_login_status(void) {
    if (@available(macOS 13.0, *)) {
        switch (SMAppService.mainAppService.status) {
            case SMAppServiceStatusNotRegistered: return 0;
            case SMAppServiceStatusEnabled: return 1;
            case SMAppServiceStatusRequiresApproval: return 2;
            case SMAppServiceStatusNotFound: return 3;
        }
    }
    return -1;
}

int argus_login_configure(int enable, char *message, size_t size) {
    if (@available(macOS 13.0, *)) {
        NSError *error = nil;
        SMAppService *service = SMAppService.mainAppService;
        BOOL success = enable ? [service registerAndReturnError:&error]
                              : [service unregisterAndReturnError:&error];
        if (!success && error) {
            snprintf(message, size, "%s", error.localizedDescription.UTF8String);
        }
        return success;
    }
    return 0;
}

void argus_open_login_items(void) {
    if (@available(macOS 13.0, *)) {
        [SMAppService openSystemSettingsLoginItems];
    }
}
