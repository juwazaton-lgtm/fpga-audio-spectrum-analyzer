`timescale 1ns/1ps
module tb_i2s_rx;
    localparam FIRST_GOLD = 11;
    localparam FRAMES = FIRST_GOLD + 1024;
    reg bclk, rst_n, ws, sd, started;
    wire signed [23:0] pcm_data;
    wire sample_valid;
    reg signed [23:0] golden [0:1023];
    reg signed [23:0] directed [0:FIRST_GOLD-1];
    reg [63:0] serial;
    reg [23:0] left_word;
    integer f, bit_no, fd;

    i2s_rx dut (.bclk(bclk), .rst_n(rst_n), .ws(ws), .sd(sd),
                .pcm_data(pcm_data), .sample_valid(sample_valid));

    // Virtual source only. Half-period rounded to the nearest ps.
    always #162.760 bclk = ~bclk;
    initial begin
        bclk = 0; rst_n = 0; ws = 0; sd = 0; started = 0;
        $readmemh("../../test_vectors/e2e/sine440/pcm.mem", golden, 0, 1023);
        fd = $fopen("pcm_signed.txt", "w");
        if (!fd) begin
            $display("FAIL");
            $finish;
        end
        directed[0]  = 24'h123456; // release reset inside an already-low WS
        directed[1]  = 24'h000000;
        directed[2]  = 24'h7fffff;
        directed[3]  = 24'h800000;
        directed[4]  = -24'sd3;
        directed[5]  = 24'haaaaaa;
        directed[6]  = 24'h555555;
        directed[7]  = 24'hdeadbe; // interrupted during data
        directed[8]  = 24'h812345;
        directed[9]  = 24'hfedcba; // interrupted just before LSB
        directed[10] = 24'h654321;

        // Transmit a packed, MSB-first 64-bit vector. At each WS transition
        // the first bit is the final padding bit of the preceding channel.
        for (f = 0; f < FRAMES; f = f + 1) begin
            if (f < FIRST_GOLD) left_word = directed[f];
            else left_word = golden[f - FIRST_GOLD];
            serial = {~f[0], left_word, (f[0] ? 7'h55 : 7'h2a),
                      f[0], ~left_word, (f[0] ? 7'h7f : 7'h00)};
            for (bit_no = 0; bit_no < 64; bit_no = bit_no + 1) begin
                @(negedge bclk);
                started = 1;
                ws = (bit_no >= 32);
                sd = serial[63-bit_no];
                rst_n = !((f == 0 && bit_no < 3) ||
                          (f == 7 && (bit_no == 10 || bit_no == 11)) ||
                          (f == 9 && bit_no == 23));
            end
        end
    end

    // Independent scoreboard: absolute rising-edge schedule, no DUT counter,
    // serial shift or transmitter loop index is used to predict outputs.
    integer ticks, frame_id, slot, pulses, gold_count, errors, missed, extra, mismatch;
    reg due;
    reg signed [23:0] expected, held;
    initial begin
        ticks = 0; pulses = 0; gold_count = 0; errors = 0;
        missed = 0; extra = 0; mismatch = 0; held = 0;
        forever begin
            @(posedge bclk);
            #1;
            if (started) begin
                frame_id = ticks / 64;
                slot = ticks % 64;
                due = (slot == 24 && frame_id != 0 && frame_id != 7 && frame_id != 9);
                if (frame_id < FIRST_GOLD) expected = directed[frame_id];
                else expected = golden[frame_id - FIRST_GOLD];
                if (ws !== (slot >= 32)) errors = errors + 1;
                if (sample_valid !== due) begin
                    if (due) missed = missed + 1;
                    else extra = extra + 1;
                    if (errors < 8)
                        $display("ERROR frame=%0d slot=%0d valid=%b expected=%b",
                                 frame_id, slot, sample_valid, due);
                    errors = errors + 1;
                end
                if (sample_valid === 1'b1) begin
                    pulses = pulses + 1;
                    if (frame_id >= FIRST_GOLD) begin
                        $fdisplay(fd, "%0d", pcm_data);
                        gold_count = gold_count + 1;
                    end
                end
                if (!rst_n) held = 0;
                else if (due) held = expected;
                if (pcm_data !== held || ^pcm_data === 1'bx) begin
                    if (errors < 8)
                        $display("ERROR frame=%0d slot=%0d pcm=%h expected=%h",
                                 frame_id, slot, pcm_data, held);
                    if (due) mismatch = mismatch + 1;
                    errors = errors + 1;
                end
                if (slot == 24 && frame_id < FIRST_GOLD)
                    $display("DIRECTED frame=%0d word=%h valid=%b output=%0d",
                             frame_id, expected, sample_valid, pcm_data);
                ticks = ticks + 1;
                if (ticks == FRAMES * 64) begin
                    $fclose(fd);
                    $display("frames=%0d checks=%0d pulses=%0d golden=%0d",
                             FRAMES, ticks, pulses, gold_count);
                    $display("mismatch=%0d missed=%0d extra=%0d errors=%0d",
                             mismatch, missed, extra, errors);
                    if (errors == 0 && pulses == 1032 && gold_count == 1024)
                        $display("PASS");
                    else $display("FAIL");
                    $finish;
                end
            end
        end
    end

    initial begin
        #25000000;
        $display("FAIL");
        $finish;
    end
endmodule
