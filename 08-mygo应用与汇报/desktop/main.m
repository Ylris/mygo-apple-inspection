#import <Cocoa/Cocoa.h>
#import <WebKit/WebKit.h>

@interface App : NSObject<NSApplicationDelegate, WKUIDelegate, WKNavigationDelegate>
@property(strong) NSWindow *window;
@property(strong) NSTask *server;
@end

@implementation App
- (void)applicationDidFinishLaunching:(NSNotification *)note {
    NSMenu *menu = [[NSMenu alloc] init];
    NSMenuItem *root = [menu addItemWithTitle:@"" action:nil keyEquivalent:@""];
    NSMenu *appMenu = [[NSMenu alloc] init];
    [appMenu addItemWithTitle:@"退出 mygo" action:@selector(terminate:) keyEquivalent:@"q"];
    [root setSubmenu:appMenu];
    [NSApp setMainMenu:menu];

    self.server = [[NSTask alloc] init];
    self.server.executableURL = [[[NSBundle mainBundle] URLForAuxiliaryExecutable:@"engine"] absoluteURL];
    self.server.arguments = @[@"--serve"];
    NSPipe *pipe = [NSPipe pipe];
    self.server.standardOutput = pipe;
    NSError *error = nil;
    BOOL launched=[self.server launchAndReturnError:&error];
    NSData *data = launched ? [pipe.fileHandleForReading availableData] : nil;
    NSString *line = data ? [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding] : @"";
    NSURL *url = [NSURL URLWithString:[line stringByTrimmingCharactersInSet:[NSCharacterSet whitespaceAndNewlineCharacterSet]]];
    if (!launched || ![url.host isEqualToString:@"127.0.0.1"]) {
        NSAlert *alert=[[NSAlert alloc] init]; alert.messageText=@"mygo 未能启动";
        alert.informativeText=error.localizedDescription ?: @"请重新打开应用。";
        [alert runModal]; [NSApp terminate:nil]; return;
    }
    self.window = [[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,1100,760)
        styleMask:NSWindowStyleMaskTitled|NSWindowStyleMaskClosable|NSWindowStyleMaskResizable|NSWindowStyleMaskMiniaturizable
        backing:NSBackingStoreBuffered defer:NO];
    self.window.title=@"mygo · 苹果品质检查";
    self.window.minSize=NSMakeSize(520,420);
    self.window.releasedWhenClosed=NO;
    WKWebView *web=[[WKWebView alloc] initWithFrame:NSZeroRect];
    web.UIDelegate=self; web.navigationDelegate=self;
    self.window.contentView=web;
    [web loadRequest:[NSURLRequest requestWithURL:url]];
    [self.window center]; [self.window makeKeyAndOrderFront:nil]; [NSApp activateIgnoringOtherApps:YES];
}

// Release verification runs the bundled, read-only smoke test in the actual app window.
- (void)webView:(WKWebView *)webView didFinishNavigation:(WKNavigation *)navigation {
    if (![[NSProcessInfo processInfo].arguments containsObject:@"--verify"]) return;
    NSURL *testURL = [[NSBundle mainBundle] URLForResource:@"verify-macos" withExtension:@"js"];
    NSString *source = [NSString stringWithContentsOfURL:testURL encoding:NSUTF8StringEncoding error:nil];
    [webView callAsyncJavaScript:[@"return await " stringByAppendingString:source]
                       arguments:@{} inFrame:nil inContentWorld:WKContentWorld.pageWorld
               completionHandler:^(id result, NSError *error) {
        if (error) fprintf(stderr, "%s\n", error.description.UTF8String);
        else printf("%s\n", [result description].UTF8String);
        if (self.server.running) [self.server terminate];
        exit(error ? 1 : 0);
    }];
}

- (void)webView:(WKWebView *)webView runOpenPanelWithParameters:(WKOpenPanelParameters *)params
initiatedByFrame:(WKFrameInfo *)frame completionHandler:(void (^)(NSArray<NSURL *> *))completionHandler {
    NSOpenPanel *panel=[NSOpenPanel openPanel];
    panel.allowsMultipleSelection=params.allowsMultipleSelection;
    panel.canChooseDirectories=NO;
    [panel beginSheetModalForWindow:self.window completionHandler:^(NSModalResponse response){
        completionHandler(response==NSModalResponseOK ? panel.URLs : nil);
    }];
}
- (BOOL)applicationShouldTerminateAfterLastWindowClosed:(NSApplication *)sender { return YES; }
- (void)applicationWillTerminate:(NSNotification *)n { if (self.server.running) [self.server terminate]; }
@end

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        NSApplication *app=[NSApplication sharedApplication]; App *delegate=[[App alloc] init];
        app.delegate=delegate; [app setActivationPolicy:NSApplicationActivationPolicyRegular]; [app run];
    }
    return 0;
}
