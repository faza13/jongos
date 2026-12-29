// Built only on explicit opt-in. macOS can relaunch this bundle to deliver a click.
#import <Cocoa/Cocoa.h>
#import <UserNotifications/UserNotifications.h>

@interface OrkNotifications : NSObject <NSApplicationDelegate, UNUserNotificationCenterDelegate>
@end

@implementation OrkNotifications

- (void)applicationWillFinishLaunching:(NSNotification *)notification {
    UNUserNotificationCenter.currentNotificationCenter.delegate = self;
}

- (void)applicationDidFinishLaunching:(NSNotification *)notification {
    NSArray *args = NSProcessInfo.processInfo.arguments;
    UNUserNotificationCenter *center = UNUserNotificationCenter.currentNotificationCenter;
    if ([args containsObject:@"enable"]) {
        [center requestAuthorizationWithOptions:UNAuthorizationOptionAlert
              completionHandler:^(BOOL granted, NSError *error) {
            if (granted && !error) puts("ok");
            exit(0);
        }];
        return;
    }
    NSUInteger i = [args indexOfObject:@"send"];
    if (i == NSNotFound || i + 1 >= args.count) {
        // Launched from Notification Center. A regular Finder launch has no response.
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 10 * NSEC_PER_SEC),
                       dispatch_get_main_queue(), ^{ exit(0); });
        return;
    }
    NSData *data = [args[i + 1] dataUsingEncoding:NSUTF8StringEncoding];
    NSArray *batch = [NSJSONSerialization JSONObjectWithData:data options:0 error:nil];
    if (![batch isKindOfClass:NSArray.class] || !batch.count) exit(1);
    [center getNotificationSettingsWithCompletionHandler:^(UNNotificationSettings *settings) {
        // macOS may have revoked permission since activation. Never request it on a poll.
        if (settings.authorizationStatus != UNAuthorizationStatusAuthorized) exit(1);
        [self sendBatch:batch center:center];
    }];
}

- (void)sendBatch:(NSArray *)batch center:(UNUserNotificationCenter *)center {
    dispatch_group_t group = dispatch_group_create();
    for (NSDictionary *item in batch) {
        UNMutableNotificationContent *content = [UNMutableNotificationContent new];
        content.title = item[@"title"];
        content.body = item[@"body"];
        UNNotificationRequest *request = [UNNotificationRequest
            requestWithIdentifier:item[@"token"] content:content trigger:nil];
        dispatch_group_enter(group);
        [center addNotificationRequest:request withCompletionHandler:^(NSError *error) {
            if (error) exit(1);
            dispatch_group_leave(group);
        }];
    }
    dispatch_group_notify(group, dispatch_get_main_queue(), ^{
        puts("ok");
        exit(0);
    });
}

- (void)userNotificationCenter:(UNUserNotificationCenter *)center
       willPresentNotification:(UNNotification *)notification
         withCompletionHandler:(void (^)(UNNotificationPresentationOptions))completion {
    completion(UNNotificationPresentationOptionBanner | UNNotificationPresentationOptionList);
}

- (void)userNotificationCenter:(UNUserNotificationCenter *)center
 didReceiveNotificationResponse:(UNNotificationResponse *)response
          withCompletionHandler:(void (^)(void))completion {
    if ([response.actionIdentifier isEqual:UNNotificationDefaultActionIdentifier]) {
        // No title, script, path or command is read from the notification.
        NSString *launcher = [NSHomeDirectory() stringByAppendingPathComponent:@".local/bin/ork"];
        NSURL *folder = NSBundle.mainBundle.bundleURL.URLByDeletingLastPathComponent;
        NSTask *task = [NSTask new];
        task.executableURL = [NSURL fileURLWithPath:launcher];
        task.arguments = @[@"--home", folder.URLByDeletingLastPathComponent.path,
                           @"notifications", @"open", response.notification.request.identifier];
        [task launchAndReturnError:nil];
    }
    completion();
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC),
                   dispatch_get_main_queue(), ^{ exit(0); });
}

@end

int main(void) {
    @autoreleasepool {
        NSApplication *app = NSApplication.sharedApplication;
        __attribute__((objc_precise_lifetime)) OrkNotifications *delegate = [OrkNotifications new];
        app.delegate = delegate;
        [app run];
    }
    return 0;
}
