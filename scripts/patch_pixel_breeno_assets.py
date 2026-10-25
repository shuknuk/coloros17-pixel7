#!/usr/bin/env python3
"""Attach an English asset provider only to the preloaded Breeno process."""
from patch_pixel_oppo_app_brand import main

JAR_SHA = '1b2a43cb0b2a1de9145114a1cfdf70c6e96c62bf70ca1a0b0743c714a622a320'
CLASS_SHA = '62e83f5efd274fcf26669d971988c50b742dc4960210178ce2eec33ebadf0316'
ASSET_PATH = '/system_ext/etc/pixel-localization/BreenoEnglishAssets.apk'

# Application is attached before this hook, and onCreate has not run yet.
# A missing/invalid asset pack leaves the original app resources in place.
INJECTION = '''
    if-eqz p1, :pixel_assets_done
    const-string v0, "panther"
    sget-object v1, Landroid/os/Build;->HARDWARE:Ljava/lang/String;
    invoke-virtual {v0, v1}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v0
    if-eqz v0, :pixel_assets_done
    invoke-virtual {p1}, Landroid/app/Application;->getApplicationInfo()Landroid/content/pm/ApplicationInfo;
    move-result-object v0
    iget v1, v0, Landroid/content/pm/ApplicationInfo;->flags:I
    and-int/lit16 v1, v1, 0x81
    if-eqz v1, :pixel_assets_done
    iget-object v0, v0, Landroid/content/pm/ApplicationInfo;->packageName:Ljava/lang/String;
    const-string v1, "com.heytap.speechassist"
    invoke-virtual {v1, v0}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v0
    if-eqz v0, :pixel_assets_done
    const/4 v7, 0x0
    :pixel_assets_try_start
    new-instance v0, Ljava/io/File;
    const-string v1, "@ASSET_PATH@"
    invoke-direct {v0, v1}, Ljava/io/File;-><init>(Ljava/lang/String;)V
    invoke-virtual {v0}, Ljava/io/File;->exists()Z
    move-result v1
    if-eqz v1, :pixel_assets_done
    const/high16 v1, 0x10000000
    invoke-static {v0, v1}, Landroid/os/ParcelFileDescriptor;->open(Ljava/io/File;I)Landroid/os/ParcelFileDescriptor;
    move-result-object v7
    invoke-static {v7}, Landroid/content/res/loader/ResourcesProvider;->loadFromApk(Landroid/os/ParcelFileDescriptor;)Landroid/content/res/loader/ResourcesProvider;
    move-result-object v1
    invoke-virtual {v7}, Landroid/os/ParcelFileDescriptor;->close()V
    const/4 v7, 0x0
    new-instance v2, Landroid/content/res/loader/ResourcesLoader;
    invoke-direct {v2}, Landroid/content/res/loader/ResourcesLoader;-><init>()V
    invoke-virtual {v2, v1}, Landroid/content/res/loader/ResourcesLoader;->addProvider(Landroid/content/res/loader/ResourcesProvider;)V
    invoke-virtual {p1}, Landroid/app/Application;->getResources()Landroid/content/res/Resources;
    move-result-object v0
    const/4 v3, 0x1
    new-array v3, v3, [Landroid/content/res/loader/ResourcesLoader;
    const/4 v4, 0x0
    aput-object v2, v3, v4
    invoke-virtual {v0, v3}, Landroid/content/res/Resources;->addLoaders([Landroid/content/res/loader/ResourcesLoader;)V
    const-string v0, "PixelBreenoAssets"
    const-string v1, "English asset layer attached"
    invoke-static {v0, v1}, Landroid/util/Log;->i(Ljava/lang/String;Ljava/lang/String;)I
    :pixel_assets_try_end
    .catch Ljava/lang/Exception; {:pixel_assets_try_start .. :pixel_assets_try_end} :pixel_assets_failed
    goto :pixel_assets_done
    :pixel_assets_failed
    move-exception v0
    if-eqz v7, :pixel_assets_log_error
    :pixel_assets_close_start
    invoke-virtual {v7}, Landroid/os/ParcelFileDescriptor;->close()V
    :pixel_assets_close_end
    .catch Ljava/lang/Exception; {:pixel_assets_close_start .. :pixel_assets_close_end} :pixel_assets_close_failed
    goto :pixel_assets_log_error
    :pixel_assets_close_failed
    move-exception v1
    :pixel_assets_log_error
    const-string v1, "PixelBreenoAssets"
    const-string v2, "Unable to attach English assets"
    invoke-static {v1, v2, v0}, Landroid/util/Log;->w(Ljava/lang/String;Ljava/lang/String;Ljava/lang/Throwable;)I
    :pixel_assets_done
'''.replace('@ASSET_PATH@', ASSET_PATH)


if __name__ == '__main__':
    main(jar_sha=JAR_SHA, class_sha=CLASS_SHA, hook='hookApplication',
         parameter='Landroid/app/Application;', parameter_name='app', locals_after=8,
         injection=INJECTION, packages=('com.heytap.speechassist',), description=__doc__,
         scope={'process_local_asset_pack': ASSET_PATH, 'hook_before_application_onCreate': True,
                'original_command_dictionaries_retained': True})
