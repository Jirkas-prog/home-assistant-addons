/* SPDX-License-Identifier: GPL-2.0-only */
/* Revalidate one reciprocal file reference. No preen, deletion or journal reset. */
#include "config.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#include <layout.h>
#include <endians.h>
#include <volume.h>
#include <dir.h>
#include "link.h"

extern int ntfs_volume_check_logfile(ntfs_volume *vol);

static int fix(ntfs_volume *vol, u64 parent_no, u64 record, unsigned expected,
               unsigned actual, const unsigned char *key, size_t size)
{
    int failed = 1;
    ntfs_inode *parent = ntfs_inode_open(vol, parent_no);
    ntfs_inode *child = ntfs_inode_open(vol, record);
    ntfs_index_context *ctx = NULL;
    if (!parent || !child || !(parent->mrec->flags & MFT_RECORD_IS_DIRECTORY) ||
        le16_to_cpu(child->mrec->sequence_number) != actual)
        goto done;
    ctx = ntfs_index_ctx_get(parent, NTFS_INDEX_I30, 4);
    if (!ctx || ntfs_index_lookup(key, size, ctx))
        goto done;
    INDEX_ENTRY *entry = ctx->entry;
    if (!entry || entry->indexed_file != MK_LE_MREF(record, expected) ||
        !matching_link(parent, child, entry) || le16_to_cpu(entry->key_length) != size ||
        memcmp(&entry->key.file_name, key, size))
        goto done;

    /* Only the high 16 bits of the existing reference are changed.
     * libntfs serializes the record with the correct multi-sector fixups. */
    entry->indexed_file = MK_LE_MREF(record, actual);
    if (ctx->is_in_root) {
        ntfs_index_entry_mark_dirty(ctx);
        failed = ntfs_inode_sync(ctx->actx->ntfs_ino) != 0;
    } else {
        failed = !ctx->ib || ntfs_ib_write(ctx, ctx->ib) != 0;
    }
done:
    if (ctx)
        ntfs_index_ctx_put(ctx);
    if (child && ntfs_inode_close(child))
        failed = 1;
    if (parent && ntfs_inode_close(parent))
        failed = 1;
    if (!failed && ntfs_device_sync(vol->dev))
        failed = 1;
    return failed;
}

int main(int argc, char **argv)
{
    unsigned long long parent, record;
    unsigned expected, actual;
    unsigned char key[576];
    char hex[1153];
    struct stat st;
    if (argc != 2 || stat(argv[1], &st))
        return 1;
    /* Regular images are used by the isolated integration tests. The app
     * only supplies an already verified and exclusively held partition fd. */
    if (!S_ISREG(st.st_mode)) {
        int fd, end = 0;
        if (!S_ISBLK(st.st_mode) || sscanf(argv[1], "/proc/self/fd/%d%n", &fd, &end) != 1 ||
            argv[1][end] || fd < 3 || (fcntl(fd, F_GETFL) & O_ACCMODE) != O_RDWR)
            return 1;
    }
    if (scanf("%llu %llu %u %u %1152[0-9a-f]", &parent, &record, &expected, &actual, hex) != 5 ||
        getchar() != '\n' || getchar() != EOF || !expected || !actual || expected == actual ||
        expected > 65535 || actual > 65535 || parent >= (1ULL << 48) || record >= (1ULL << 48) ||
        strlen(hex) % 2)
        return 1;
    size_t size = strlen(hex) / 2;
    for (size_t i = 0; i < size; i++)
        if (sscanf(hex + 2*i, "%2hhx", key + i) != 1)
            return 1;
    const FILE_NAME_ATTR *fn = (const FILE_NAME_ATTR *)key;
    if (size < sizeof(*fn) || !fn->file_name_length ||
        size != sizeof(*fn) + 2u * fn->file_name_length || MREF_LE(fn->parent_directory) != parent)
        return 1;

    /* Forensic mode skips implicit mount-time changes. Perform the two
     * safety checks normally bundled with those changes explicitly. */
    ntfs_volume *vol = ntfs_mount(argv[1], NTFS_MNT_FORENSIC);
    if (!vol)
        return 1;
    int failed = NVolReadOnly(vol) || (vol->flags & VOLUME_IS_DIRTY) ||
        ntfs_volume_check_hiberfile(vol, 0) < 0 || ntfs_volume_check_logfile(vol) < 0 ||
        fix(vol, parent, record, expected, actual, key, size);
    if (ntfs_umount(vol, FALSE))
        failed = 1;
    return failed ? 1 : 0;
}
