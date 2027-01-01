#include "native/save-transport.h"
#include "bridge-sram.h"
#include "native/save-files.h"
#include "native/save-record.h"
#include <sys/stat.h>
#include <unistd.h>

#include <assert.h>
#include <stdio.h>
#include <string.h>

static uint8_t save[XULU_STOCK_SRAM_BYTES], sram[XULU_STOCK_SRAM_BYTES];
static uint8_t readback[XULU_STOCK_SRAM_BYTES];

struct mock { bool window, change_read, fail_read, blank_fifo, miss_first_byte, drop_first_byte, clear_on_close, wrote; unsigned starts, ends, reads, writes, eeprom, base; };

static bool transfer(void *p, enum xulu_sram_operation operation, const uint8_t frame[8],
                     uint32_t timing, uint32_t *words, unsigned count)
{
    struct mock *mock = p;
    uint32_t address = (uint32_t)frame[1] << 24 | (uint32_t)frame[2] << 16 |
                       (uint32_t)frame[3] << 8 | frame[4];
    assert(!frame[5] && !frame[7]);
    if (frame[0] == 0xc1) {
        assert(operation == XULU_SRAM_REPLY && timing == 0xaf000000 && count == 1);
        if (address == 0x0b6b0000 || address == 0x0c200000) {
            assert(!mock->window && address == ((mock->eeprom++ & 1) ? 0x0c200000u : 0x0b6b0000u));
        } else if (address == 0x0d000000) {
            assert(!mock->window);
            mock->window = true;
            ++mock->starts;
        } else {
            assert(address == 0x0d210000 && mock->window);
            mock->window = false;
            ++mock->ends;
            if (mock->clear_on_close && mock->wrote) memset(sram, 0xff, sizeof(sram));
            mock->wrote = false;
        }
        words[0] = 0xffffff00;
        return true;
    }

    assert(mock->window);
    if (frame[0] == 0x87) {
        assert(operation == XULU_SRAM_REPLY && timing == 0xaf000000 && count == 1);
        assert(address >= 0x08000000 && address < 0x08080000 && !(address & 0xff));
        mock->base = (address - 0x08000000) / 2;
        if ((!mock->miss_first_byte && !mock->drop_first_byte) || mock->base != 0) sram[mock->base] = frame[6];
        mock->miss_first_byte = false;
        words[0] = 0xffffff00;
    } else if (frame[0] == 0x7e) {
        assert(operation == XULU_SRAM_WRITE && timing == 0xe9000000 && count == 128);
        assert(!frame[1] && !frame[3] && frame[4] == 0x7e);
        ++mock->writes;
        mock->wrote = true;
        unsigned base = mock->base;
        sram[base + 1] = frame[2];
        sram[base + 2] = frame[6];
        for (unsigned j = 3; j < 128; ++j) {
            assert((words[j - 3] & 0xff00ffffu) == 0x7e);
            sram[base + j] = words[j - 3] >> 16;
        }
        for (unsigned j = 125; j < 128; ++j) assert(words[j] == 0);
    } else {
        assert(!frame[0] && operation == XULU_SRAM_READ && timing == 0xa9180000 && count == 128);
        if (mock->fail_read) return false;
        assert(address >= 0x08000000 && address < 0x08080000 && !(address & 511));
        unsigned base = (address - 0x08000000) / 2;
        ++mock->reads;
        if (mock->change_read && mock->reads==1025) sram[0]^=1;
        for (unsigned j = 0; j < 128; ++j)
            words[j] = mock->blank_fifo ? UINT32_MAX :
                (uint32_t)sram[base + j * 2 + 1] << 16 | sram[base + j * 2] | 0xff00ff00;
    }
    return true;
}

static bool paired_transfer(void *context, const uint8_t first[8], const uint8_t rest[8],
                            const uint32_t fifo[128])
{
    uint32_t reply;
    uint32_t words[128];
    memcpy(words, fifo, sizeof(words));
    return transfer(context, XULU_SRAM_REPLY, first, 0xaf000000, &reply, 1) &&
           transfer(context, XULU_SRAM_WRITE, rest, 0xe9000000, words, 128);
}

static void rom_file(const char *path, const char *code)
{
    uint8_t header[0x160] = {0};
    memcpy(header + 0xc, code, 4);
    FILE *file = fopen(path, "wb");
    assert(file && fwrite(header, 1, sizeof(header), file) == sizeof(header) && !fclose(file));
}

static void file_roundtrip(struct mock *mock, const struct xulu_sram_bus *bus)
{
    assert(!mkdir("fat:", 0700));
    assert(!mkdir("fat:/dsystem", 0700));
    rom_file("fat:/Tetris.nds", "ATRP");
    rom_file("fat:/SM64.nds", "ASME");
    uint8_t cleared[512] = {0};
    FILE *journal = fopen("fat:/dsystem/lastsave.sdb", "wb");
    assert(journal && fwrite(cleared, 1, sizeof(cleared), journal) == sizeof(cleared));
    assert(!fclose(journal));
    assert(xulu_stage_native_save("fat:/Tetris.nds", bus, 2));
    assert(mock->eeprom == 2);
    assert(sram[1337] == 0xff && sram[0] == 0xff);
    assert(access("fat:/Tetris.SAV", F_OK) != 0); // Created on writeback.
    sram[1337] = 0x84;
    unsigned same_title_writes = mock->writes;
    assert(xulu_stage_native_save("fat:/Tetris.nds", bus, 2));
    assert(mock->writes == same_title_writes && sram[1337] == 0x84);
    assert(access("fat:/Tetris.SAV", F_OK) != 0);
    assert(!access("fat:/dsystem/lastsave.sdb", F_OK));
    FILE *imported = fopen("fat:/SM64.SAV", "wb");
    const uint8_t tail[] = {0xa1, 0xb2, 0xc3, 0xd4, 0xe5};
    memset(save, 0xff, sizeof(save));
    save[1337] = 0x44;
    assert(imported && fwrite(save, 1, sizeof(save), imported) == sizeof(save));
    assert(fwrite(tail, 1, sizeof(tail), imported) == sizeof(tail) && !fclose(imported));
    assert(xulu_stage_native_save("fat:/SM64.nds", bus, 2));
    assert(sram[1337] == 0x44 && sram[0] == 0xff);
    // A same-title boot with erased SRAM must still try the disk copy.
    memset(sram, 0xff, sizeof(sram));
    assert(xulu_stage_native_save("fat:/SM64.nds", bus, 2));
    assert(sram[1337] == 0x44);
    sram[1337] = 0x35;
    // Model an interruption after moving the previous save aside.
    assert(!rename("fat:/SM64.SAV", "fat:/SM64.SAV.xulu-old"));
    mock->fail_read = true;
    assert(!xulu_stage_native_save("fat:/Tetris.nds", bus, 2));
    assert(sram[1337] == 0x35 && !access("fat:/dsystem/lastsave.sdb", F_OK));
    mock->fail_read = false;
    assert(xulu_stage_native_save("fat:/Tetris.nds", bus, 2));
    assert(sram[1337] == 0x84);
    imported = fopen("fat:/SM64.SAV", "rb");
    assert(imported && !fseek(imported, sizeof(save), SEEK_SET));
    uint8_t copy[sizeof(tail)];
    assert(fread(copy, 1, sizeof(copy), imported) == sizeof(copy) &&
           !memcmp(copy, tail, sizeof(tail)) && fgetc(imported) == EOF && !fclose(imported));
    assert(xulu_stage_native_save("fat:/SM64.nds", bus, 2));
    assert(sram[1337] == 0x35);
    assert(mock->eeprom && !(mock->eeprom & 1));
    uint8_t padded[XULU_SAVE_RECORD_BYTES] = {0};
    size_t used = xulu_stock_save_record("/Previous Game.SAV", padded);
    assert(used && used < 512);
    memset(padded + used, 0xa5, sizeof(padded) - used);
    journal = fopen("fat:/dsystem/lastsave.sdb", "wb");
    assert(journal && fwrite(padded, 1, sizeof(padded), journal) == sizeof(padded));
    assert(fwrite(padded, 1, sizeof(padded), journal) == sizeof(padded) && !fclose(journal));
    sram[1337] = 0x62;
    assert(xulu_stage_native_save("fat:/Tetris.nds", bus, 2));
    assert(sram[1337] == 0x84);
    FILE *previous = fopen("fat:/Previous Game.SAV", "rb");
    assert(previous && !fseek(previous, 1337, SEEK_SET) && fgetc(previous) == 0x62);
    assert(!fclose(previous));
    journal = fopen("fat:/dsystem/lastsave.sdb", "wb");
    assert(journal && fwrite("unknown", 1, 7, journal) == 7 && !fclose(journal));
    sram[0] = 0x73;
    FILE *target = fopen("fat:/Tetris.SAV", "r+b");
    assert(target && fputc(0x4d, target) == 0x4d && !fclose(target));
    mock->miss_first_byte = true;
    unsigned writes_before = mock->writes, setup_before = mock->eeprom;
    assert(xulu_stage_native_save("fat:/Tetris.nds", bus, 2));
    assert(mock->writes - writes_before == 2049 && sram[0] == 0x4d);
    assert(mock->eeprom - setup_before == 2); // One pair, even with a retry.
    FILE *recovered = fopen("fat:/dsystem/xulu-recovery-000/sram.bin", "rb");
    assert(recovered && fgetc(recovered) == 0x73 && !fclose(recovered));
    journal = fopen("fat:/dsystem/xulu-recovery-000/lastsave.sdb", "rb");
    uint8_t original[7];
    assert(journal && fread(original, 1, 7, journal) == 7 &&
           !memcmp(original, "unknown", 7) && fgetc(journal) == EOF && !fclose(journal));
    target = fopen("fat:/SM64.SAV", "r+b");
    assert(target && fputc(0x72, target) == 0x72 && !fclose(target));
    mock->drop_first_byte = true;
    assert(!xulu_stage_native_save("fat:/SM64.nds", bus, 2));
    assert(access("fat:/dsystem/lastsave.sdb", F_OK) != 0);
    target = fopen("fat:/SM64.SAV", "rb");
    assert(target && fgetc(target) == 0x72 && !fclose(target));
    puts("Save switching, interrupted writeback, orphan backup, stripe retry and persistent mismatch passed.");

    // Reproduce the report: control replies arrive, but every data lane
    // reads FF, even while the write window is open. The same symptom
    // can occur whether writes were ignored or reads were redirected.
    mock->drop_first_byte = false;
    mock->blank_fifo = true;
    assert(!xulu_stage_native_save("fat:/SM64.nds", bus, 2));
    assert(sram[0] == 0x72); // This model accepted the actual upload.
    assert(access("fat:/dsystem/lastsave.sdb", F_OK) != 0);
    target = fopen("fat:/SM64.SAV", "rb");
    assert(target && fgetc(target) == 0x72 && !fclose(target));
    puts("All-FF data with valid control replies neither replaced the save nor recorded a launch.");

    mock->blank_fifo = false;
    assert(!mkdir("fat:/Games", 0700));
    const char game[] = "fat:/Games/Classic Word Games - DSi Test.nds";
    const char game_save[] = "fat:/Games/Classic Word Games - DSi Test.SAV";
    rom_file(game, "VCWE");
    target = fopen(game_save, "wb");
    assert(target && fputc(0x31, target) == 0x31 && !fclose(target));
    const unsigned prior_reads = mock->reads, prior_writes = mock->writes;
    assert(!xulu_stage_native_save("Classic Word Games - DSi Test.nds", bus, 2));
    assert(mock->reads == prior_reads && mock->writes == prior_writes);
    assert(access("fat:/dsystem/lastsave.sdb", F_OK) != 0);
    // Stock XMenu leaves an empty file or one zero-filled sector after
    // writeback. Opening the browser must not rotate or delete either.
    const char *marker="fat:/dsystem/lastsave.sdb";
    uint8_t zeros[512]={0};
    for (unsigned n=0;n<=512;n+=512) {
        target=fopen(marker,"wb");
        assert(target && fwrite(zeros,1,n,target)==n && !fclose(target));
        for (unsigned attempt=0;attempt<2;attempt++) {
            assert(xulu_stage_native_save(NULL,bus,0));
            target=fopen(marker,"rb");
            assert(target);
            for (unsigned i=0;i<n;i++) assert(fgetc(target)==0);
            assert(fgetc(target)==EOF && !ferror(target) && !fclose(target));
        }
    }
    assert(mock->reads==prior_reads && mock->writes==prior_writes);
    puts("PASS repeated stock completion markers stay idle until the next game");
    assert(xulu_stage_native_save(game, bus, 2) && sram[0] == 0x31);
    sram[0] = 0x62;
    assert(xulu_stage_native_save(NULL, bus, 0));
    target = fopen(game_save, "rb");
    assert(target && fgetc(target) == 0x62 && !fclose(target));
    const char dsi_save[] = "fat:/Games/Classic Word Games - DSi Test.dsi.SAV";
    assert(xulu_stage_game_save(game, bus, 2, true) && sram[0] == 0x62);
    journal = fopen("fat:/dsystem/lastsave.sdb", "rb");
    assert(journal);
    size_t count = fread(padded, 1, sizeof(padded), journal);
    char owner[XULU_SAVE_PATH_BYTES];
    assert(!fclose(journal) && xulu_stock_save_parse(padded, count, owner));
    assert(!strcmp(owner, dsi_save + 4));
    sram[0] = 0x81;
    assert(xulu_stage_native_save(game, bus, 2) && sram[0] == 0x62);
    sram[0] = 0x33;
    assert(xulu_stage_game_save(game, bus, 2, true) && sram[0] == 0x81);
    assert(xulu_stage_native_save(NULL, bus, 0));
    target = fopen(game_save, "rb");
    assert(target && fgetc(target) == 0x33 && !fclose(target));
    target = fopen(dsi_save, "rb");
    assert(target && fgetc(target) == 0x81 && !fclose(target));
    // Simulate stock overwriting the DSi save with erased SRAM.
    memset(save, 0xff, sizeof(save));
    target = fopen(dsi_save, "wb");
    assert(target && fwrite(save, 1, sizeof(save), target) == sizeof(save) && !fclose(target));
    assert(xulu_stage_game_save(game, bus, 2, true) && sram[0] == 0x81);
    target = fopen(dsi_save, "rb");
    assert(target && fgetc(target) == 0x81 && !fclose(target));
    assert(xulu_stage_native_save(NULL, bus, 0));
    puts("Erased DSi writeback recovered from the previous populated launch.");
    puts("DSi save seeded once and both pending mode switches preserved progress.");
    xulu_set_shared_save(true);
    assert(xulu_stage_game_save(game,bus,2,true) && sram[0]==0x33);
    sram[0]=0x74;
    assert(xulu_stage_native_save(NULL,bus,0));
    assert(xulu_stage_native_save(game,bus,2) && sram[0]==0x74);
    sram[0]=0x92;
    assert(xulu_stage_native_save(NULL,bus,0));
    assert(xulu_stage_game_save(game,bus,2,true) && sram[0]==0x92);
    assert(xulu_stage_native_save(NULL,bus,0));
    target=fopen(dsi_save,"rb");
    assert(target && fgetc(target)==0x81 && !fclose(target));
    xulu_set_shared_save(false);
    puts("PASS standard shared save DSi to DS to DSi and separate file isolation");
    char save_path[XULU_SAVE_PATH_BYTES];
    assert(xulu_stock_save_path("fat:/Games/Example.SRL", save_path));
    assert(!strcmp(save_path, "/Games/Example.SAV"));
    puts("The DSi game's absolute path restored and wrote back the save in its own folder.");
}

int main(int argc, char **argv)
{
    for (unsigned i = 0; i < sizeof(save); ++i) save[i] = i ^ (i >> 8) ^ (i >> 16);
    static uint8_t samples[2*XULU_STOCK_SRAM_BYTES];
    struct mock check={0};
    const struct xulu_sram_bus readOnly={&check,transfer,NULL};
    assert(bridge_compare_sram(&readOnly,samples)==SAMPLE_UNIFORM);
    sram[1]=1;
    assert(bridge_compare_sram(&readOnly,samples)==SAMPLE_MATCH);
    check.reads=0;
    check.change_read=true;
    assert(bridge_compare_sram(&readOnly,samples)==SAMPLE_CHANGED);
    check.fail_read=true;
    assert(bridge_compare_sram(&readOnly,samples)==SAMPLE_ERROR);
    assert(!check.writes && !check.window && check.starts==check.ends);
    puts("PASS read-only SRAM comparison, uniform, unstable and failed reads");
    struct mock mock = {0};
    const struct xulu_sram_bus bus = {&mock, transfer, paired_transfer};
    assert(xulu_sram_write(&bus, save));
    assert(xulu_sram_read(&bus, readback));
    assert(mock.writes == 2048 && mock.reads == 1024);
    assert(!memcmp(save, sram, sizeof(save)) && !memcmp(save, readback, sizeof(save)));
    mock.fail_read = true;
    assert(!xulu_sram_read(&bus, readback));
    assert(!mock.window && mock.starts == 3 && mock.ends == 3);
    puts("Stock SRAM command framing, full snapshot roundtrip and failure cleanup passed.");
    mock.fail_read = false;
    mock.clear_on_close = true;
    memset(readback, 0xff, sizeof(readback));
    struct xulu_sram_sample sample = {0};
    assert(xulu_sram_retry_changed(&bus, save, readback, &sample));
    assert(sample.valid && sample.offset == 0 && sample.observed == save[0]);
    assert(xulu_sram_read(&bus, readback) && readback[0] == 0xff);
    mock.clear_on_close = false;
    if (argc == 2) {
        assert(!chdir(argv[1]));
        mock.fail_read = false;
        file_roundtrip(&mock, &bus);
    }
}
