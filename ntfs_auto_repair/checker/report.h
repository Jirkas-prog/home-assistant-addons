/* SPDX-License-Identifier: GPL-2.0-only */
/* Structured diagnostics for the read-only ntfsprogs-plus 1.0.0 build.
 * Keep names out of the system log, even if a filename contains a newline. */
#include <unistd.h>
#include <locale.h>
#include "link.h"

static FILE *report;
static unsigned long long entries, directories, sequences, examples;
static int complete, skipped;

static void json_text(const char *text)
{
    const unsigned char *p = (const unsigned char *)text;
    for (; *p; ++p) {
        if (*p < 32 || *p == '"' || *p == '\\')
            fprintf(report, "\\u%04x", (unsigned)*p);
        else
            fputc(*p, report);
    }
}

static void issue(ntfs_inode *parent, ntfs_inode *child, INDEX_ENTRY *entry)
{
    if (examples++ >= 32)
        return;
    FILE_NAME_ATTR *fn = &entry->key.file_name;
    size_t size = le16_to_cpu(entry->key_length);
    char path[4096] = {0};
    char *name = NULL;
    if (size >= sizeof(*fn) && size == sizeof(*fn) + 2u * fn->file_name_length &&
        size + offsetof(INDEX_ENTRY, key) <= le16_to_cpu(entry->length))
        name = ntfs_attr_name_get(fn->file_name, fn->file_name_length);
    if (parent->mft_no != FILE_root && !utils_inode_get_name(parent, path, sizeof(path)))
        snprintf(path, sizeof(path), "[MFT %llu]", (unsigned long long)parent->mft_no);
    fprintf(report, "{\"type\":\"issue\",\"parent\":%llu,\"record\":%llu,"
            "\"expected\":%u,\"path\":\"", (unsigned long long)parent->mft_no,
            (unsigned long long)MREF_LE(entry->indexed_file), MSEQNO_LE(entry->indexed_file));
    json_text(path);
    fputc('/', report);
    json_text(name ? name : "?");
    free(name);
    if (child) {
        fprintf(report, "\",\"kind\":\"sequence\",\"actual\":%u",
            le16_to_cpu(child->mrec->sequence_number));
        if (matching_link(parent, child, entry)) {
            fputs(",\"key\":\"", report);
            for (size_t i = 0; i < size; i++)
                fprintf(report, "%02x", ((const unsigned char *)fn)[i]);
            fputc('"', report);
        }
    } else {
        fputs("\",\"kind\":\"unreadable\",\"actual\":null", report);
    }
    fputs("}\n", report);
    fflush(report);
}

static void progress(void)
{
    if (++entries % 1024 == 0) {
        fprintf(report, "{\"type\":\"progress\",\"entries\":%llu,\"directories\":%llu}\n",
                entries, directories);
        fflush(report);
    }
}

static int check_only(int argc, char **argv);

int main(int argc, char **argv)
{
    if (argc != 2 || argv[1][0] != '/')
        return 1;
    setlocale(LC_CTYPE, "");
    report = fdopen(dup(STDOUT_FILENO), "w");
    if (!report || !freopen("/dev/null", "w", stdout) || !freopen("/dev/null", "w", stderr))
        return 1;
    char *args[] = { "ntfsck", "-n", "--", argv[1], NULL };
    int status = check_only(4, args);
    if (!complete || skipped || !directories || fsck_fixes ||
        (status != RETURN_FS_NO_ERRORS && status != RETURN_FS_ERRORS_LEFT_UNCORRECTED))
        return 1;
    unsigned long long errors = sequences + fsck_errors;
    fprintf(report, "{\"type\":\"summary\",\"entries\":%llu,\"directories\":%llu,"
            "\"errors\":%llu,\"other_errors\":%d}\n", entries, directories, errors, fsck_errors);
    return fclose(report) ? 1 : (errors ? 2 : 0);
}
